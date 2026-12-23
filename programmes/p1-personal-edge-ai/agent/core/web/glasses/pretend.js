// Pretend glasses for the browser, to try Cauta without the G2: open /glasses/app/index.html?pretend on the Pi.
// Keys: Enter = press, arrows = turn, Escape = press twice, M = hold. It refuses what the real glasses refuse.
// With Even's kit (sdk.js) it plays the Even app underneath, so the real kit is tried too. Without it, it plays the kit.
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
    const inside = (box.paddingLength ?? 0) + (box.borderWidth ?? 0);
    if (box.borderWidth) { pen.strokeStyle = `rgba(61,238,124,${box.borderColor / 15})`; pen.lineWidth = box.borderWidth * 2; pen.beginPath(); pen.roundRect(box.xPosition * 2 + 1, box.yPosition * 2 + 1, box.width * 2 - 2, box.height * 2 - 2, box.borderRadius * 2); pen.stroke(); }
    (box.content ?? "").split("\n").forEach((line, i) => { pen.globalAlpha = .3 + .7 * (box.textColor ?? 4) / 4; pen.fillText(line, (box.xPosition + inside) * 2, (box.yPosition + inside + i * 27) * 2 + 3); pen.globalAlpha = 1; });
  }
}
function lay({ containerTotalNum, textObject = [], imageObject = [], menuObject }) {
  if (pretend.away) return false;
  const all = [...textObject, ...imageObject];
  must(all.length === containerTotalNum, "containerTotalNum is wrong");
  must(textObject.length <= 8 && imageObject.length <= 4, "too many containers");
  must(textObject.filter(box => box.isEventCapture === 1).length === 1, "exactly one container takes the presses");
  must(textObject.find(box => box.isEventCapture === 1).content === " ", "the box that takes the turns would scroll its words");
  must(new Set(all.map(box => box.containerID)).size === all.length, "two containers with one number");
  for (const box of all) must(box.containerName.length <= 16 && box.xPosition + box.width <= 576 && box.yPosition + box.height <= 288, `${box.containerName} does not fit`);
  for (const box of textObject) must(box.content.length <= 1000, "too much text at the start");
  for (const box of imageObject) must(box.width >= 20 && box.width <= 288 && box.height >= 20 && box.height <= 144, "picture size");
  const items = menuObject?.menuItems ?? [];
  must(items.length <= 10 && items.every(item => item.itemID && new TextEncoder().encode(item.itemName).length <= 32), "the glasses' own menu");
  pretend.menu = items.map(item => item.itemName);
  boxes.clear(); all.forEach(box => boxes.set(box.containerID, { ...box })); paint();
  return true;
}
const pretend = globalThis.pretend = {
  slow: 100, // how long one picture takes, in milliseconds
  refuse: 0, switched: [], // how often the microphone does not start, and what it was told
  wrong: [], calls: 0, pictures: 0, texts: 0, microphone: false, left: false, screen,
  away: false, menu: [], // away: the glasses are in their case
  send: kind => tell("sysEvent", { eventType: kind || undefined, eventSource: 2 }),
  double: kind => { pretend.send(kind); tell("textEvent", { eventType: kind || undefined, containerID: 2, containerName: "body" }); }, // one press, reported twice
  choose: name => tell("menuItemClickEvent", { itemID: pretend.menu.indexOf(name) + 1 }),
  hear: (bytes, speakerRole) => pretend.microphone && tell("audioEvent", { speakerRole, source: "glasses", audioPcm: globalThis._listenEvenAppMessage ? Array.from(bytes) : bytes }),
  go: fix => globalThis._listenEvenAppMessage ? push("appLocationChanged", { accuracy: 5, ...fix }) : moved({ accuracy: 5, ...fix }),
  battery: batteryLevel => globalThis._listenEvenAppMessage ? push("deviceStatusChanged", { sn: "pretend", connectType: "connected", batteryLevel }) : status({ batteryLevel }), here: null, camera: null, moving: false,
  text: () => [...boxes.values()].map(box => box.content).filter(content => content?.trim()).join("\n"),
};
const push = (method, data) => globalThis._listenEvenAppMessage({ type: "listen_even_app_data", method, data });
const tell = (type, jsonData) => globalThis._listenEvenAppMessage ? push("evenHubEvent", { type, jsonData }) : hear({ [type]: jsonData });
let busy = false;
const slowly = async (ms, act) => { must(!busy || ms < 0, "two changes at once"); await new Promise(done => setTimeout(done, Math.abs(ms))); pretend.calls++; return act(); };
const app = {
  createStartUpPageContainer: async wish => made ? 1 : lay(wish) ? (made = true, 0) : 3,
  rebuildPageContainer: async wish => lay(wish),
  textContainerUpgrade: ({ containerID, containerName, content, textColor }) => slowly(-60, () => {
    if (pretend.away) return false;
    const box = boxes.get(containerID);
    must(box?.containerName === containerName && box.content !== undefined, "no such text");
    must(new TextEncoder().encode(content).length <= 999, `too much text: ${content.length}`);
    must(content.split("\n").length * 27 <= box.height + 27, `too many lines in ${containerName}`);
    pen.font = "400 42px ui-rounded, system-ui";
    for (const line of content.split("\n")) must(pen.measureText(line).width <= (box.width - 2 * (box.paddingLength ?? 0)) * 2, `too wide: ${line}`);
    must(textColor === undefined || textColor >= 0 && textColor <= 4, "text brightness"); pretend.texts++;
    box.content = content; box.textColor = textColor ?? box.textColor; paint(); return true;
  }),
  updateImageRawData: async ({ containerID, imageData }) => {
    if (pretend.away) return "sendFailed";
    must(!busy, "two pictures at once"); busy = true;
    const picture = await createImageBitmap(new Blob([new Uint8Array(imageData)]));
    await new Promise(done => setTimeout(done, pretend.slow));
    busy = false;
    const box = boxes.get(containerID); must(box, `no place for picture ${containerID}`); must(picture.width === box.width && picture.height === box.height, "picture of another size");
    box.picture = picture; paint(); pretend.pictures++; return "success";
  },
  audioControl: async on => { pretend.switched.push(on); if (on && pretend.refuse > 0) { pretend.refuse--; return false; } pretend.microphone = on; return true; },
  getDeviceInfo: async () => ({ model: "g2", sn: "pretend", status: { sn: "pretend", connectType: "connected", batteryLevel: 88 } }),
  getAppLocation: async ({ accuracy } = {}) => pretend.only && accuracy !== pretend.only ? null : pretend.here,
  startAppLocationUpdates: async () => { pretend.moving = true; },
  stopAppLocationUpdates: async () => { pretend.moving = false; },
  onAppLocationChanged: act => { moved = act; return () => { moved = () => { }; }; },
  captureImageFromCamera: async () => pretend.camera && { path: "/photo.jpg", name: "photo.jpg", mimeType: "image/jpeg", size: pretend.camera.length, base64: pretend.camera },
  onDeviceStatusChanged: act => { status = act; return () => { }; },
  shutDownPageContainer: async () => { pretend.left = true; },
  getLocalStorage: async name => localStorage.getItem(`glasses-${name}`) ?? "",
  setLocalStorage: async (name, value) => (localStorage.setItem(`glasses-${name}`, value), true),
  onEvenHubEvent: act => { hear = act; return () => { hear = () => { }; }; },
};
export const waitForEvenAppBridge = async () => app;
globalThis.flutter_inappwebview = { // the line between Even's kit and the Even app
  async callHandler(_, message) {
    const { method, data = {} } = typeof message === "string" ? JSON.parse(message) : message;
    if (method === "audioControl") return app.audioControl(data.isOpen);
    if (method === "getGlassesInfo") return app.getDeviceInfo();
    if (method === "getLocalStorage") return app.getLocalStorage(data.key);
    if (method === "setLocalStorage") return app.setLocalStorage(data.key, data.value);
    return app[method](data);
  },
};
addEventListener("keydown", ({ key, target }) => { const kind = { Enter: 0, ArrowUp: 1, ArrowDown: 2, Escape: 3, m: 9 }[key]; if (kind !== undefined && !target.closest("form")) pretend.send(kind); });
