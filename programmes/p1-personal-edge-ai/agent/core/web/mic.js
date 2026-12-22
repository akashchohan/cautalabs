// Runs on the browser's sound thread: packs the microphone into pieces of a tenth of a second.
class Mic extends AudioWorkletProcessor {
  sound = new Int16Array(1600); // 0.1 s at 16,000 samples a second
  filled = 0;
  total = 0;

  process([[samples]]) {
    for (const sample of samples ?? []) {
      this.sound[this.filled++] = Math.max(-1, Math.min(1, sample)) * 32767;
      this.total += sample * sample;
      if (this.filled === this.sound.length) {
        this.port.postMessage({ sound: this.sound.buffer.slice(0), loud: Math.sqrt(this.total / this.filled) });
        this.filled = this.total = 0;
      }
    }
    return true;
  }
}
registerProcessor("mic", Mic);

// The other way round: plays pieces that come from the webcam's microphone, a fifth of a second late so that it runs smoothly.
class Far extends AudioWorkletProcessor {
  pieces = [];
  at = 0;
  left = 0;
  runs = false;

  constructor() {
    super();
    this.port.onmessage = ({ data }) => {
      const piece = new Int16Array(data);
      this.pieces.push(piece);
      this.left += piece.length;
      while (this.left > 9600) { this.left -= this.pieces.shift().length - this.at; this.at = 0; } // too late: skip ahead
      if (this.left >= 3200) this.runs = true;
    };
  }

  process(_, [[out]]) {
    for (let i = 0; this.runs && i < out.length; i++) {
      if (!this.pieces.length) { this.runs = false; break; }
      out[i] = this.pieces[0][this.at++] / 32768;
      this.left--;
      if (this.at === this.pieces[0].length) { this.pieces.shift(); this.at = 0; }
    }
    return true;
  }
}
registerProcessor("far", Far);
