class PCMProcessor extends AudioWorkletProcessor {
    constructor() {
        super();

        this.targetSampleRate = 16000;
        this.ratio = sampleRate / this.targetSampleRate;

        this.position = 0;
        this.sum = 0;
        this.count = 0;

        this.buffer = new Int16Array(320);
        this.bufferIndex = 0;
    }

    process(inputs) {
        const input = inputs[0]?.[0];

        if (!input) {
            return true;
        }

        for (const sample of input) {
            this.sum += sample;
            this.count++;
            this.position++;

            if (this.position >= this.ratio) {
                const average = this.sum / this.count;
                const value = Math.max(-1, Math.min(1, average));

                this.buffer[this.bufferIndex++] =
                    value < 0
                        ? value * 32768
                        : value * 32767;

                this.position -= this.ratio;
                this.sum = 0;
                this.count = 0;

                if (this.bufferIndex === this.buffer.length) {
                    const chunk = this.buffer.buffer;

                    this.port.postMessage(chunk, [chunk]);

                    this.buffer = new Int16Array(320);
                    this.bufferIndex = 0;
                }
            }
        }

        return true;
    }
}

registerProcessor("pcm-processor", PCMProcessor);