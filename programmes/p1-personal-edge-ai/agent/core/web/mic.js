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

// What Cauta itself plays, with its moment, so the ears can take it out of the microphone's sound.
class Played extends AudioWorkletProcessor {
  sound = new Int16Array(1600);
  at = -1; // the number of the next sample at 16,000 a second
  sum = 0;
  count = 0;
  still = 1e9; // samples since it last played something

  process([[samples]]) {
    for (let i = 0; i < 128; i++) {
      const sample = samples?.[i] ?? 0, number = Math.floor((currentFrame + i) * 16000 / sampleRate);
      this.still = Math.abs(sample) > 1e-4 ? 0 : this.still + 1;
      if (number !== this.at && this.count) {
        this.sound[this.at % 1600] = Math.max(-1, Math.min(1, this.sum / this.count)) * 32767;
        if (this.at % 1600 === 1599 && this.still < sampleRate / 2) this.port.postMessage({ at: this.at - 1599, sound: this.sound.buffer.slice(0) });
        this.sum = this.count = 0;
      }
      this.at = number;
      this.sum += sample;
      this.count++;
    }
    return true;
  }
}
registerProcessor("played", Played);
