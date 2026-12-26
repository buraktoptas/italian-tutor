export class AudioManager {
    constructor() {
        this.context = null;
        this.stream = null;
        this.source = null;
        this.processor = null;
        this.silentGain = null;

        this.playbackTime = 0;
        this.activeSources = new Set();
    }

    async start(onAudio) {
        this.context = new AudioContext({
            latencyHint: "interactive",
        });

        await this.context.resume();

        this.stream = await navigator.mediaDevices.getUserMedia({
            audio: {
                channelCount: 1,
                echoCancellation: true,
                noiseSuppression: true,
                autoGainControl: true,
            },
        });

        await this.context.audioWorklet.addModule(
            "/static/audio-processor.js"
        );

        this.source = this.context.createMediaStreamSource(
            this.stream
        );

        this.processor = new AudioWorkletNode(
            this.context,
            "pcm-processor"
        );

        this.processor.port.onmessage = (event) => {
            onAudio(event.data);
        };

        this.silentGain = this.context.createGain();
        this.silentGain.gain.value = 0;

        this.source.connect(this.processor);
        this.processor.connect(this.silentGain);
        this.silentGain.connect(this.context.destination);
    }

    play(data) {
        if (!this.context || !data.byteLength) {
            return;
        }

        const pcm = new Int16Array(data);
        const samples = new Float32Array(pcm.length);

        for (let i = 0; i < pcm.length; i++) {
            samples[i] = pcm[i] / 32768;
        }

        const buffer = this.context.createBuffer(
            1,
            samples.length,
            24000
        );

        buffer.copyToChannel(samples, 0);

        const source = this.context.createBufferSource();

        source.buffer = buffer;
        source.connect(this.context.destination);

        const startTime = Math.max(
            this.context.currentTime + 0.02,
            this.playbackTime
        );

        this.activeSources.add(source);

        source.onended = () => {
            this.activeSources.delete(source);
            source.disconnect();
        };

        source.start(startTime);

        this.playbackTime = startTime + buffer.duration;
    }

    interrupt() {
        for (const source of this.activeSources) {
            try {
                source.stop();
            } catch {
                // Source has already stopped.
            }

            source.disconnect();
        }

        this.activeSources.clear();

        this.playbackTime = this.context
            ? this.context.currentTime
            : 0;
    }

    async stop() {
        this.interrupt();

        if (this.processor) {
            this.processor.port.onmessage = null;
            this.processor.disconnect();
        }

        this.source?.disconnect();
        this.silentGain?.disconnect();

        this.stream?.getTracks().forEach((track) => {
            track.stop();
        });

        if (this.context && this.context.state !== "closed") {
            await this.context.close();
        }

        this.context = null;
        this.stream = null;
        this.source = null;
        this.processor = null;
        this.silentGain = null;
        this.playbackTime = 0;
    }
}