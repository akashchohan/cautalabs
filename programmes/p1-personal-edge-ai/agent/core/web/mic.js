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
