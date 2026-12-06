import type { SpacerWeapon } from './SpacerWeapons'

export class CockpitAudio {
  private context?: AudioContext
  enabled = false

  async setEnabled(enabled: boolean) {
    this.enabled = enabled
    if (!enabled) return
    try {
      this.context ??= new AudioContext()
      await this.context.resume()
    } catch {
      this.enabled = false
    }
  }

  pulse(kind: SpacerWeapon) {
    switch (kind) {
      case 'blade':
        this.tone('sawtooth', 178, 490, 0.22, 0.057)
        this.tone('triangle', 660, 322, 0.34, 0.095)
        break
      case 'missile':
        this.tone('triangle', 93, 52, 0.43, 0.14)
        this.tone('sawtooth', 212, 78, 0.29, 0.047)
        break
      case 'disintegrator':
        this.tone('triangle', 370, 75, 0.18, 0.12)
        this.tone('sine', 129, 38, 0.22, 0.13)
        break
    }
  }

  shieldImpact(kind: 'laser' | 'missile') {
    this.tone('triangle', kind === 'missile' ? 124 : 225, 47, 0.21, 0.22)
    this.tone('sine', 560, 178, 0.16, 0.1)
  }

  impact(destroyed: boolean) {
    const duration = destroyed ? 0.53 : 0.21
    this.tone('sine', destroyed ? 102 : 159, 32, duration, 0.23)
    const context = this.context
    if (!this.enabled || !context || context.state !== 'running') return
    const length = Math.floor(duration * context.sampleRate)
    const buffer = context.createBuffer(1, length, context.sampleRate)
    const samples = buffer.getChannelData(0)
    for (let i = 0; i < length; i++) {
      samples[i] = (Math.random() * 2 - 1) * (1 - i / length) ** 3
    }
    const source = context.createBufferSource()
    const filter = context.createBiquadFilter()
    const gain = context.createGain()
    source.buffer = buffer
    filter.type = 'lowpass'
    filter.frequency.value = destroyed ? 760 : 1350
    gain.gain.value = 0.33
    source.connect(filter).connect(gain).connect(context.destination)
    source.start()
  }

  private tone(shape: OscillatorType, from: number, to: number, duration: number, volume: number) {
    const context = this.context
    if (!this.enabled || !context || context.state !== 'running') return
    const now = context.currentTime
    const oscillator = context.createOscillator()
    const gain = context.createGain()
    oscillator.type = shape
    oscillator.frequency.setValueAtTime(from, now)
    oscillator.frequency.exponentialRampToValueAtTime(to, now + duration)
    gain.gain.setValueAtTime(0.001, now)
    gain.gain.linearRampToValueAtTime(volume, now + 0.008)
    gain.gain.exponentialRampToValueAtTime(0.001, now + duration)
    oscillator.connect(gain).connect(context.destination)
    oscillator.start(now)
    oscillator.stop(now + duration)
  }
}
