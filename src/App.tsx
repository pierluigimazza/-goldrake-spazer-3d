import { Canvas } from '@react-three/fiber'
import {
  ChevronRight, Crosshair, Maximize, Minimize, Radar, RotateCw, Volume2, VolumeX,
} from 'lucide-react'
import {
  Component, memo, Suspense, useCallback, useEffect, useRef, useState,
  type ComponentProps, type ReactNode,
} from 'react'
import { initialTelemetry, type FlightTelemetry } from './Combat'
import { CockpitAudio } from './audio'
import { exteriorFieldOfView, type CockpitPhase } from './CockpitApproach'
import { useFlightControls } from './flight'
import { Scene } from './Scene'

const digits = (value: number, width = 2) => String(Math.round(value)).padStart(width, '0')
const compassMarks = [-45, -30, -15, 0, 15, 30, 45]
const fleetStages = {
  approach: { label: 'CONTATTO CAPITALE', title: 'Nave madre Vega' },
  launch: { label: 'BAIE DI LANCIO APERTE', title: 'Lancio minidischi' },
  formation: { label: 'FLOTTA VEGA', title: 'Schieramento in corso' },
  combat: { label: 'INGAGGIO', title: 'Minidischi Vega' },
  regroup: { label: 'ONDATA NEUTRALIZZATA', title: 'Settore libero' },
} satisfies Record<FlightTelemetry['stage'], { label: string; title: string }>

class RenderBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (this.state.failed) return <RenderFallback />
    return this.props.children
  }
}

function RenderFallback() {
  return (
    <div className="scene-fallback" role="alert">
      <strong>Visuale 3D non disponibile</strong>
      <p>Ricarica la pagina in un browser con WebGL 2 attivo.</p>
      <button className="action" onClick={() => window.location.reload()}>Ricarica</button>
    </div>
  )
}

const GameView = memo(function GameView({ touch, ...scene }: ComponentProps<typeof Scene> & { touch: boolean }) {
  return (
    <div className="visual">
      <RenderBoundary>
        <Canvas
          camera={{ fov: exteriorFieldOfView, near: 0.055, far: 2700, position: [0, 0, 0] }}
          dpr={touch ? 1 : [1, 1.5]}
          gl={{ antialias: !touch, alpha: false, powerPreference: 'high-performance' }}
          shadows="percentage"
          fallback={<RenderFallback />}
        >
          <Suspense fallback={null}><Scene {...scene} /></Suspense>
        </Canvas>
      </RenderBoundary>
    </div>
  )
})

function Compass({ bearing }: { bearing: number }) {
  const course = (Math.round(bearing) + 360) % 360
  return (
    <div className="compass" aria-hidden="true">
      <div className="compass__marks">
        {compassMarks.map((mark) => {
          const value = (course + mark + 360) % 360
          return <span key={mark}>{digits(value, 3)}</span>
        })}
      </div>
      <div className="compass__ticks" />
      <span className="compass__pin" />
      <span className="compass__course">{digits(course, 3)}°</span>
    </div>
  )
}

function FlightOverlay({ telemetry, active }: { telemetry: FlightTelemetry; active: boolean }) {
  const flash = telemetry.hitFlash > 0
  const stage = fleetStages[telemetry.stage]
  const engaged = telemetry.stage === 'combat'
  const targetName = telemetry.targetKind === 'serpente' ? 'Minidisco Serpente' : 'Minidisco Classico'
  const deploying = telemetry.stage === 'launch' || telemetry.stage === 'formation'
  const wave = `ONDATA ${digits(telemetry.wave)}`

  return (
    <div className="flight-hud" aria-hidden="true">
      <div className="flight-hud__left">
        <div className="hud-title"><Radar size={13} /> NAVIGAZIONE</div>
        <div className="hud-text">Fascia esterna</div>
        <div className="hud-sub">SETTORE 07</div>
      </div>
      <Compass bearing={telemetry.bearing} />
      <div className="flight-hud__right" data-stage={telemetry.stage}>
        <div className="hud-title"><span className="contact-dot" /> {stage.label}</div>
        <div className="hud-text">{engaged && telemetry.contact ? targetName : stage.title}</div>
        <div className="hud-sub fleet-status" data-testid="contact-status">
          <span>{wave}</span>
          {deploying && <strong>{digits(telemetry.launched)} / {digits(telemetry.waveSize)} USCITI</strong>}
          {engaged && <strong>{digits(telemetry.remaining)} / {digits(telemetry.waveSize)} ATTIVI</strong>}
        </div>
        {deploying && (
          <div className="fleet-track">
            {Array.from({ length: telemetry.waveSize }, (_, index) => (
              <i key={index} data-filled={index < telemetry.launched} />
            ))}
          </div>
        )}
        {engaged && telemetry.contact && (
          <div className="target-readout">
            <span>{digits(telemetry.range * 10, 3)} m</span>
            <div className="target-integrity">
              {[1, 2, 3].map(segment => (
                <i key={segment} data-filled={segment <= Math.round(telemetry.integrity * 3)} />
              ))}
            </div>
          </div>
        )}
      </div>
      {active && telemetry.targetVisible && telemetry.contact && (
        <div
          className={`target-bracket${telemetry.locked ? ' target-bracket--locked' : ''}`}
          style={{ left: `${50 + telemetry.targetX * 50}%`, top: `${50 - telemetry.targetY * 50}%` }}
        >
          <i /><i /><i /><i />
        </div>
      )}
      <div
        className={`reticle${telemetry.locked ? ' reticle--locked' : ''}${flash ? ' reticle--hit' : ''}`}
        data-testid="aim-reticle"
        data-locked={telemetry.locked}
        data-engaged={engaged}
      >
        <span className="reticle__arc" />
        <span className="reticle__axes" />
        <span className="reticle__center" />
        {flash && <span className="reticle__impact" />}
      </div>
      {active && (flash || telemetry.locked) && (
        <div className={`shot-feedback${flash ? ' shot-feedback--hit' : ''}`}>
          {flash ? (telemetry.hitDestroyed ? 'BERSAGLIO NEUTRALIZZATO' : 'IMPATTO CONFERMATO') : 'BERSAGLIO AGGANCIATO'}
        </div>
      )}
    </div>
  )
}

export default function App() {
  const [phase, setPhase] = useState<CockpitPhase>('exterior')
  const [active, setActive] = useState(false)
  const [ready, setReady] = useState(false)
  const [sound, setSound] = useState(false)
  const [fullscreen, setFullscreen] = useState(false)
  const [telemetry, setTelemetry] = useState(initialTelemetry)
  const [touch] = useState(() => matchMedia('(pointer: coarse)').matches)
  const frame = useRef<HTMLDivElement>(null)
  const start = useRef<HTMLButtonElement>(null)
  const shade = useRef<HTMLDivElement>(null)
  const [audio] = useState(() => new CockpitAudio())
  const controls = useFlightControls(active)
  const onReady = useCallback(() => setReady(true), [])
  const onShot = useCallback(() => audio.pulse(), [audio])
  const onImpact = useCallback((destroyed: boolean) => audio.impact(destroyed), [audio])

  const finishEntry = useCallback(() => {
    setPhase('flight')
    setActive(true)
    frame.current?.focus({ preventScroll: true })
  }, [])

  const endFlight = useCallback(() => {
    setActive(false)
    start.current?.focus({ preventScroll: true })
  }, [])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.code === 'Escape' && active) endFlight()
    }
    const onFullscreen = () => setFullscreen(Boolean(document.fullscreenElement))
    window.addEventListener('keydown', onKey)
    document.addEventListener('fullscreenchange', onFullscreen)
    return () => {
      window.removeEventListener('keydown', onKey)
      document.removeEventListener('fullscreenchange', onFullscreen)
    }
  }, [active, endFlight])

  const beginFlight = () => {
    if (phase === 'exterior' && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setPhase('entering')
      return
    }
    finishEntry()
  }

  const startLabel = phase === 'exterior' ? 'Entra in cabina' : phase === 'entering' ? 'Ingresso in cabina' : 'Riprendi'

  const toggleSound = async () => {
    await audio.setEnabled(!sound)
    setSound(audio.enabled)
  }

  const toggleFullscreen = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else await document.documentElement.requestFullscreen()
    } catch {
      setFullscreen(Boolean(document.fullscreenElement))
    }
  }

  return (
    <main className="game-shell">
      <header className="masthead">
        <div className="identity">
          <span className="spacer-mark" aria-hidden="true"><i /></span>
          <div className="identity__name">
            <h1>SPACER</h1>
            <span>SIMULATORE TATTICO</span>
          </div>
        </div>
        <div className="operation">
          <span>MISSIONE</span>
          <strong>Intercettazione Vega</strong>
        </div>
        <div className="system">
          <div className="system__signal">
            <i className={ready ? 'online' : ''} />
            <span>{ready ? 'SISTEMI ONLINE' : 'AVVIO SISTEMI'}</span>
          </div>
          <button
            className="icon-btn"
            type="button"
            onClick={() => void toggleSound()}
            aria-label={sound ? 'Disattiva audio' : 'Attiva audio'}
            aria-pressed={sound}
          >{sound ? <Volume2 size={17} /> : <VolumeX size={17} />}</button>
          {document.fullscreenEnabled && (
            <button
              className="icon-btn"
              type="button"
              onClick={() => void toggleFullscreen()}
              aria-label={fullscreen ? 'Esci da schermo intero' : 'Schermo intero'}
            >{fullscreen ? <Minimize size={16} /> : <Maximize size={16} />}</button>
          )}
        </div>
      </header>

      <section
        {...controls.aimBindings}
        ref={frame}
        tabIndex={0}
        className="viewport"
        aria-label={phase === 'flight' ? 'Visuale di volo appena dietro il casco di Actarus' : 'Modulo di pilotaggio di Actarus'}
        data-testid="flight-viewport"
        data-ready={ready}
        data-active={active}
        data-phase={phase}
        data-stage={telemetry.stage}
        data-wave={telemetry.wave}
        data-wave-size={telemetry.waveSize}
        data-launched={telemetry.launched}
        data-remaining={telemetry.remaining}
      >
        <GameView
          touch={touch}
          input={controls.input}
          onTelemetry={setTelemetry}
          onShot={onShot}
          onImpact={onImpact}
          onReady={onReady}
          phase={phase}
          shade={shade}
          onEntered={finishEntry}
        />

        {!ready && <div className="loading" role="status"><i /> INIZIALIZZAZIONE COCKPIT</div>}
        {ready && phase === 'flight' && (
          <>
            <FlightOverlay telemetry={telemetry} active={active} />
            <span className="sr-only" role="status">{fleetStages[telemetry.stage].title}</span>
          </>
        )}
        <div className="entry-shade" ref={shade} aria-hidden="true" />
        {ready && active && telemetry.stage === 'combat' && (
          <button className="touch-fire" type="button" aria-label="Spara" {...controls.fireBindings}>
            <Crosshair size={24} /><span>SPARA</span>
          </button>
        )}
        <div className="rotate-device">
          <RotateCw aria-hidden="true" size={28} />
          <strong>Ruota l’iPad</strong>
          <p>Usa lo Spacer in orizzontale.</p>
        </div>
      </section>

      <footer className="statusbar">
        <div className="engagement" aria-label="Statistiche d'intercettazione">
          <div><span>COLPI</span><strong data-testid="shots">{digits(telemetry.shots)}</strong></div>
          <div><span>IMPATTI</span><strong data-testid="hits">{digits(telemetry.hits)}</strong></div>
          <div><span>ABBATTUTI</span><strong data-testid="destroyed">{digits(telemetry.destroyed)}</strong></div>
        </div>
        <div className="control-guide">
          <div className="control-guide__desktop" aria-label="Comandi">
            <span><kbd>WASD</kbd> Volo</span>
            <span><kbd>MOUSE</kbd> Mira</span>
            <span><kbd>SPAZIO</kbd> Spara</span>
          </div>
          <div className="control-guide__touch">Trascina per mirare <span>·</span> Premi Spara</div>
        </div>
        <button
          ref={start}
          className={`action${active ? ' action--active' : ''}`}
          type="button"
          disabled={!ready || phase === 'entering'}
          onClick={active ? endFlight : beginFlight}
        >
          {active ? <><span className="pause-icon" /> Pausa</> : <>{startLabel} {phase !== 'entering' && <ChevronRight className="action__arrow" size={14} />}</>}
        </button>
      </footer>
    </main>
  )
}
