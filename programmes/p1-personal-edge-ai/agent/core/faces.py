"""Who is in the picture. Names and face prints stay on the Pi; a model in the cloud gets only the name.

Only people the owner has added are recognised. Everybody else is "someone", and nothing about them is kept.
The two models are from OpenCV (YuNet, MIT; SFace, Apache 2.0). Get them once with: python -m core.faces
"""

import hashlib
import json
import re
import shutil
import threading
import urllib.request
from pathlib import Path

SOURCE = "https://huggingface.co/opencv"
FINDER = ("face_detection_yunet", "face_detection_yunet_2023mar.onnx", "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4")
READER = ("face_recognition_sface", "face_recognition_sface_2021dec.onnx", "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79")
ALIKE = 0.42  # OpenCV suggests 0.363; a wrong name is worse than none
PRINTS = 6  # pictures kept of each person: other light, glasses, a beard


class FaceProblem(Exception):
    """The message is safe to show."""


class Faces:
    def __init__(self, folder: Path, models: Path):
        self.folder, self.models = folder, models
        self.lock = threading.Lock()  # the models are not made for two at a time
        self.tools = None

    @property
    def ready(self) -> bool:
        return all((self.models / name).exists() for _, name, _ in (FINDER, READER))

    def _load(self):
        if not self.ready:
            raise FaceProblem("The face models are not on the Pi yet")
        if self.tools is None:
            import cv2  # half a second, so only when somebody needs it

            self.tools = cv2, cv2.FaceDetectorYN.create(str(self.models / FINDER[1]), "", (320, 320), 0.75), cv2.FaceRecognizerSF.create(str(self.models / READER[1]), "")
        return self.tools

    def _prints(self, picture: bytes) -> list[dict]:
        """Every face in the picture, the biggest first: where it is, and its print (128 numbers of length 1)."""
        import numpy

        with self.lock:
            cv2, finder, reader = self._load()
            image = cv2.imdecode(numpy.frombuffer(picture, numpy.uint8), cv2.IMREAD_COLOR)
            if image is None:
                raise FaceProblem("That is not a picture I can read")
            high, wide = image.shape[:2]
            if max(high, wide) > 1280:
                part = 1280 / max(high, wide)
                image = cv2.resize(image, (round(wide * part), round(high * part)), interpolation=cv2.INTER_AREA)
                high, wide = image.shape[:2]
            finder.setInputSize((wide, high))
            _, found = finder.detect(image)
            faces = []
            for face in sorted(found if found is not None else [], key=lambda f: -f[2] * f[3])[:8]:
                print_ = reader.feature(reader.alignCrop(image, face)).flatten()
                faces.append({"x": float(face[0] / wide), "y": float(face[1] / high), "w": float(face[2] / wide), "h": float(face[3] / high), "print": print_ / numpy.linalg.norm(print_)})
        return faces

    def known(self) -> dict[str, list[list[float]]]:
        return {data["name"]: data["prints"] for data in (json.loads(file.read_text()) for file in sorted(self.folder.glob("*.json")))} if self.folder.exists() else {}

    def names(self) -> list[str]:
        return sorted(self.known(), key=str.casefold)

    def who(self, picture: bytes) -> list[dict]:
        """Every face with its name, or "" for somebody it does not know. Nothing of the picture is kept."""
        people, faces, taken = self.known(), self._prints(picture), set()
        for face in faces:
            print_ = face.pop("print")
            scores = {name: max(float(print_ @ old) for old in prints) for name, prints in people.items() if name not in taken}
            best = max(scores, key=scores.get, default="")
            face["alike"] = round(scores.get(best, 0.0), 2)
            face["name"] = best if face["alike"] >= ALIKE else ""
            taken.add(face["name"])
        return faces

    def _file(self, name: str) -> Path:
        return self.folder / (hashlib.sha256(name.casefold().encode()).hexdigest()[:16] + ".json")

    def add(self, name: str, picture: bytes) -> str:
        """Remember the biggest face in the picture under this name."""
        name = re.sub(r"\s+", " ", name).strip()[:40]
        if not name:
            raise FaceProblem("Who is it? A name is missing")
        faces = self._prints(picture)
        if not faces:
            raise FaceProblem("I can't see a face there. Closer, with light on the face")
        if len(faces) > 1 and faces[1]["w"] > faces[0]["w"] * 0.6:
            raise FaceProblem("There is more than one face. Take a picture with only this person")
        if faces[0]["w"] < 0.08:
            raise FaceProblem("The face is too small. Go closer")
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        file = self._file(name)
        prints = json.loads(file.read_text())["prints"] if file.exists() else []
        prints = [*prints, [round(float(x), 5) for x in faces[0]["print"]]][-PRINTS:]
        file.touch(mode=0o600)
        file.write_text(json.dumps({"name": name, "prints": prints}))
        return name

    def forget(self, name: str) -> bool:
        file = self._file(name.strip())
        found = file.exists()
        file.unlink(missing_ok=True)
        return found


def in_words(faces: list[dict]) -> str:
    """For a model: the names, from left to right. It never gets the print."""
    named = [face for face in sorted(faces, key=lambda f: f["x"]) if face["name"]]
    if not named:
        return ""
    others = len(faces) - len(named)
    return f"(You know who this is, from left to right: {', '.join(face['name'] for face in named)}{f', and {others} you do not know' if others else ''}. Use the name like a friend.) "


def get_models(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for project, name, sha in (FINDER, READER):
        if (folder / name).exists():
            continue
        half = folder / (name + ".part")
        with urllib.request.urlopen(f"{SOURCE}/{project}/resolve/main/{name}", timeout=60) as source, half.open("wb") as target:
            shutil.copyfileobj(source, target)
        if hashlib.sha256(half.read_bytes()).hexdigest() != sha:
            half.unlink()
            raise SystemExit(f"{name} is not the file it should be, so it was thrown away")
        half.rename(folder / name)
        print("got", name)


if __name__ == "__main__":
    get_models(Path.home() / ".local/share/cauta/models")
