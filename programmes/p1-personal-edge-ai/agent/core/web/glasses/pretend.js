// Pretend glasses for the browser, to try Cauta without the G2: open /glasses/app/index.html?pretend on the Pi.
// Keys: Enter = press, arrows = turn, Escape = press twice, M = hold. It refuses what the real glasses refuse.
const must = (fine, why) => { if (!fine) { pretend.wrong.push(why); throw new Error(why); } };
const screen = document.createElement("canvas"), pen = screen.getContext("2d");
screen.width = 1152; screen.height = 576;
document.body.append(screen);
const boxes = new Map();
let hear = () => { }, moved = () => { }, status = () => { }, made = false;

function paint() {
  pen.fillStyle = "#000"; pen.fillRect(0, 0, 1152, 576);
  pen.fillStyle = "#3dee7c"; pen.font = "400 42px ui-rounded, system-ui"; pen.textBaseline = "top";
  for (const box of boxes.values()) {
    if (box.picture) { pen.drawImage(box.picture, box.xPosition * 2, box.yPosition * 2, box.width * 2, box.height * 2); pen.globalCompositeOperation = "multiply"; pen.fillRect(box.xPosition * 2, box.yPosition * 2, box.width * 2, box.height * 2); pen.globalCompositeOperation = "source-over"; }
    (box.content ?? "").split("\n").forEach((line, i) => pen.fillText(line, box.xPosition * 2, (box.yPosition + i * 27) * 2 + 3));
  }
}
function lay({ containerTotalNum, textObject = [], imageObject = [] }) {
  const all = [...textObject, ...imageObject];
  must(all.length === containerTotalNum, "containerTotalNum is wrong");
  must(textObject.length <= 8 && imageObject.length <= 4, "too many containers");
  must(textObject.filter(box => box.isEventCapture === 1).length === 1, "exactly one container takes the presses");
  must(new Set(all.map(box => box.containerID)).size === all.length, "two containers with one number");
  for (const box of all) must(box.containerName.length <= 16 && box.xPosition + box.width <= 576 && box.yPosition + box.height <= 288, `${box.containerName} does not fit`);
  for (const box of textObject) must(box.content.length <= 1000, "too much text at the start");
  for (const box of imageObject) must(box.width >= 20 && box.width <= 288 && box.height >= 20 && box.height <= 144, "picture size");
  boxes.clear(); all.forEach(box => boxes.set(box.containerID, { ...box })); paint();
  return 0;
}
const pretend = globalThis.pretend = {
  wrong: [], calls: 0, microphone: false, left: false, screen,
  send: kind => hear({ sysEvent: { eventType: kind || undefined, eventSource: 2 } }),
  hear: bytes => pretend.microphone && hear({ audioEvent: { audioPcm: bytes } }),
  go: fix => moved({ accuracy: 5, ...fix }), battery: batteryLevel => status({ batteryLevel }), here: null, camera: null, moving: false,
  text: () => [...boxes.values()].map(box => box.content).filter(content => content?.trim()).join("\n"),
};
let busy = false;
const slowly = async (ms, act) => { must(!busy || ms < 0, "two changes at once"); await new Promise(done => setTimeout(done, Math.abs(ms))); pretend.calls++; return act(); };
export const waitForEvenAppBridge = async () => ({
  createStartUpPageContainer: async wish => made ? 1 : (made = true, lay(wish)),
  rebuildPageContainer: async wish => lay(wish),
  textContainerUpgrade: ({ containerID, containerName, content }) => slowly(-60, () => {
    const box = boxes.get(containerID);
    must(box?.containerName === containerName && box.content !== undefined, "no such text");
    must(new TextEncoder().encode(content).length <= 999, `too much text: ${content.length}`);
    must(content.split("\n").length * 27 <= box.height + 27, `too many lines in ${containerName}`);
    pen.font = "400 42px ui-rounded, system-ui";
    for (const line of content.split("\n")) must(pen.measureText(line).width <= box.width * 2, `too wide: ${line}`);
    box.content = content; paint(); return true;
  }),
  updateImageRawData: async ({ containerID, imageData }) => {
    must(!busy, "two pictures at once"); busy = true;
    const picture = await createImageBitmap(new Blob([imageData]));
    await new Promise(done => setTimeout(done, 100));
    const box = boxes.get(containerID); must(picture.width === box.width && picture.height === box.height, "picture of another size");
    box.picture = picture; busy = false; paint();
  },
  audioControl: async on => (pretend.microphone = on, true),
  getAppLocation: async () => pretend.here,
  startAppLocationUpdates: async () => { pretend.moving = true; },
  stopAppLocationUpdates: async () => { pretend.moving = false; },
  onAppLocationChanged: act => { moved = act; return () => { moved = () => { }; }; },
  captureImageFromCamera: async () => pretend.camera && { base64: pretend.camera },
  onDeviceStatusChanged: act => { status = act; return () => { }; },
  shutDownPageContainer: async () => { pretend.left = true; },
  getLocalStorage: async name => localStorage.getItem(`glasses-${name}`) ?? "",
  setLocalStorage: async (name, value) => (localStorage.setItem(`glasses-${name}`, value), true),
  onEvenHubEvent: act => { hear = act; return () => { hear = () => { }; }; },
});
addEventListener("keydown", ({ key, target }) => { const kind = { Enter: 0, ArrowUp: 1, ArrowDown: 2, Escape: 3, m: 9 }[key]; if (kind !== undefined && !target.closest("form")) pretend.send(kind); });
