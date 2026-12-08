import { Canvas } from '@react-three/fiber'
import {
  ChevronRight, ChevronsUp, Crosshair, Disc3, Maximize, Minimize, Radar, Rocket, RotateCcw, RotateCw, Shield,
  TriangleAlert, Volume2, VolumeX, Zap,
} from 'lucide-react'
import {
  Component, memo, Suspense, useCallback, useEffect, useRef, useState,
  type ComponentProps, type CSSProperties, type ReactNode, type RefObject,
} from 'react'
import { initialTelemetry, lockDuration, type FlightTelemetry } from './Combat'
import { CockpitAudio } from './audio'
import { exteriorFieldOfView, type CockpitPhase } from './CockpitApproach'
import { ExpandedRadar, type RadarContact } from './CockpitRadar'
import { useFlightControls } from './flight'
import { Scene } from './Scene'
import { weaponIds, weaponSpecs, type SpacerWeapon } from './SpacerWeapons'

const digits = (value: number, width = 2) => String(Math.round(value)).padStart(width, '0')
const compassMarks = [-45, -30, -15, 0, 15, 30, 45]
const weaponIcons = { disintegrator: Zap, blade: Disc3, missile: Rocket } satisfies Record<SpacerWeapon, typeof Zap>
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

function contactDirection(x: number, y: number, z: number) {
  const distance = Math.hypot(x, y, z)
  if (!distance) return 'VICINO'

  const direction = []
  if (z > distance * 0.32) direction.push('DIETRO')
  if (y > distance * 0.32) direction.push('SOPRA')
  if (y < distance * -0.32) direction.push('SOTTO')
  if (x > distance * 0.36) direction.push('DESTRA')
  if (x < distance * -0.36) direction.push('SINISTRA')
  return direction.join(' · ') || 'DAVANTI'
}

function PursuitCue({ contact }: { contact: RadarContact }) {
  const lateral = Math.hypot(contact.x, contact.y)
  if (lateral < 0.01) return null
  const angle = Math.atan2(-contact.y, contact.x)

  return (
    <div
      className="pursuit-cue"
      data-rear={contact.z > 0}
      style={{ left: `${50 + 34 * Math.cos(angle)}%`, top: `${50 + 29 * Math.sin(angle)}%` }}
    >
      <ChevronRight size={24} style={{ rotate: `${angle}rad` }} />
    </div>
  )
}

function ShieldImpact({ telemetry }: { telemetry: FlightTelemetry }) {
  if (!telemetry.damageKind || telemetry.shieldHit <= 0) return null

  const { damageX: x, damageY: y, damageZ: z, shieldHit } = telemetry
  const angle = Math.hypot(x, y) > 0.06 ? Math.atan2(-y, x) : z > 0 ? Math.PI / 2 : -Math.PI / 2
  return (
    <div
      key={telemetry.damageSequence}
      className="shield-impact"
      data-testid="shield-impact"
      data-kind={telemetry.damageKind}
      data-sequence={telemetry.damageSequence}
      style={{
        '--impact-x': `${50 + 36 * Math.cos(angle)}%`,
        '--impact-y': `${50 + 31 * Math.sin(angle)}%`,
        '--impact-angle': `${angle}rad`,
        '--impact-strength': shieldHit,
        '--impact-spread': 1.48 - 0.92 * shieldHit,
      } as CSSProperties}
    >
      <i className="shield-impact__wave" />
      <span className="shield-impact__marker"><ChevronRight size={19} strokeWidth={2.25} /></span>
    </div>
  )
}

interface WeaponSelectorProps {
  selected: SpacerWeapon
  cooldown: number
  active: boolean
  onSelect: (weapon: SpacerWeapon, fromPointer: boolean) => void
}

function WeaponSelector({ selected, cooldown, active, onSelect }: WeaponSelectorProps) {
  return (
    <div className="weapon-selector" role="group" aria-label="Armi dello Spacer" data-testid="weapon-selector"
      onPointerDown={event => event.stopPropagation()}>
      {weaponIds.map((weapon, index) => {
        const label = weaponSpecs[weapon].label
        const Icon = weaponIcons[weapon]
        const pressed = weapon === selected
        return (
          <button
            key={weapon}
            className="weapon-selector__button"
            type="button"
            aria-label={label}
            aria-keyshortcuts={`${index + 1}`}
            aria-pressed={pressed}
            disabled={!active}
            data-weapon={weapon}
            onClick={event => onSelect(weapon, event.detail > 0)}
          >
            <Icon size={16} aria-hidden="true" />
            <span>{label}</span>
            <kbd aria-hidden="true">{index + 1}</kbd>
            {pressed && <i aria-hidden="true" style={{ scale: `${1 - cooldown} 1` }} />}
          </button>
        )
      })}
    </div>
  )
}

function FlightOverlay({ telemetry, active, trackingHud }: {
  telemetry: FlightTelemetry
  active: boolean
  trackingHud: RefObject<HTMLDivElement | null>
}) {
  const flash = telemetry.hitFlash > 0
  const stage = fleetStages[telemetry.stage]
  const engaged = telemetry.stage === 'combat' && telemetry.mission === 'active'
  const targetName = telemetry.targetKind === 'serpente' ? 'Minidisco Serpente' : 'Minidisco Classico'
  const deploying = telemetry.stage === 'launch' || telemetry.stage === 'formation'
  const wave = `ONDATA ${digits(telemetry.wave)}`
  const shield = Math.round(telemetry.shield * 100)
  const selected = engaged ? telemetry.radarContacts.find(contact => contact.selected) : undefined
  const threat = telemetry.incoming === 'missile' ? 'MISSILE IN ARRIVO' : 'LASER IN ARRIVO'
  const lockTimer = telemetry.locked && telemetry.lockRemaining > 0
  const following = lockTimer && telemetry.contact && telemetry.targetVisible
  const takingDamage = telemetry.damageKind && telemetry.shieldHit > 0
  const seconds = (Math.ceil(telemetry.lockRemaining * 10) / 10).toFixed(1).replace('.', ',')

  return (
    <div className="flight-hud" ref={trackingHud} aria-hidden="true">
      <ShieldImpact telemetry={telemetry} />
      <div className="flight-hud__left" data-low={shield < 30} data-impact={takingDamage ? telemetry.damageKind : undefined}>
        <div className="hud-title"><Shield size={13} /> SCUDI</div>
        <div className="shield-value"><strong data-testid="shield">{shield}</strong><span>%</span></div>
        <div className="shield-track"><i style={{ width: `${shield}%` }} /></div>
        {takingDamage && (
          <div className="damage-readout">
            <strong><TriangleAlert size={12} /> SCUDI COLPITI</strong>
            <span>{contactDirection(telemetry.damageX, telemetry.damageY, telemetry.damageZ)}</span>
          </div>
        )}
        {engaged && telemetry.incoming && (
          <div className="threat-readout" data-threat={telemetry.incoming}>
            <strong><TriangleAlert size={12} /> {threat}</strong>
            <span>{contactDirection(telemetry.incomingX, telemetry.incomingY, telemetry.incomingZ)}</span>
          </div>
        )}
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
        {selected && !telemetry.targetVisible && (
          <div className="target-direction">{contactDirection(selected.x, selected.y, selected.z)}</div>
        )}
      </div>
      {(active || lockTimer) && engaged && selected && !telemetry.targetVisible && <PursuitCue contact={selected} />}
      {(active || lockTimer) && telemetry.targetVisible && telemetry.contact && (
        <div
          className={`target-bracket${following ? ' target-bracket--locked' : ''}`}
          style={following ? undefined : { left: `${50 + telemetry.targetX * 50}%`, top: `${50 - telemetry.targetY * 50}%` }}
        >
          <i /><i /><i /><i />
        </div>
      )}
      <div
        className={`reticle${telemetry.locked ? ' reticle--locked' : ''}${flash ? ' reticle--hit' : ''}`}
        data-testid="aim-reticle"
        data-locked={telemetry.locked}
        data-engaged={engaged}
        data-following={following}
        data-visible={!lockTimer || following}
      >
        <span className="reticle__arc" />
        <span className="reticle__axes" />
        <span className="reticle__center" />
        {flash && <span className="reticle__impact" />}
      </div>
      {(lockTimer || (active && flash)) && (
        <div className="aim-feedback">
          {lockTimer && (
            <div className="lock-feedback" data-testid="lock-countdown">
              <span><Crosshair size={12} /> AGGANCIO AUTOMATICO</span>
              <strong>{seconds} s</strong>
              <i style={{ scale: `${telemetry.lockRemaining / lockDuration} 1` }} />
            </div>
          )}
          {active && flash && (
            <div className="shot-feedback">
              {telemetry.hitDestroyed ? 'BERSAGLIO NEUTRALIZZATO' : 'IMPATTO CONFERMATO'}
            </div>
          )}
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
  const [sortie, setSortie] = useState(0)
  const [radarExpanded, setRadarExpanded] = useState(false)
  const [telemetry, setTelemetry] = useState(initialTelemetry)
  const [touch] = useState(() => matchMedia('(pointer: coarse)').matches)
  const frame = useRef<HTMLDivElement>(null)
  const start = useRef<HTMLButtonElement>(null)
  const shade = useRef<HTMLDivElement>(null)
  const trackingHud = useRef<HTMLDivElement>(null)
  const radar = useRef<readonly RadarContact[]>([])
  const [audio] = useState(() => new CockpitAudio())
  const defeated = telemetry.mission === 'defeat'
  const running = active && !defeated
  const controls = useFlightControls(running)
  const onReady = useCallback(() => setReady(true), [])
  const onShot = useCallback((weapon: SpacerWeapon) => audio.pulse(weapon), [audio])
  const onImpact = useCallback((destroyed: boolean) => audio.impact(destroyed), [audio])
  const onShieldHit = useCallback((kind: 'laser' | 'missile') => audio.shieldImpact(kind), [audio])
  const onTelemetry = useCallback((next: FlightTelemetry) => {
    radar.current = next.radarContacts
    setTelemetry(next)
  }, [])

  const finishEntry = useCallback(() => {
    setPhase('flight')
    setActive(true)
    frame.current?.focus({ preventScroll: true })
  }, [])

  const endFlight = useCallback(() => {
    setActive(false)
    start.current?.focus({ preventScroll: true })
  }, [])

  const restartSortie = () => {
    controls.input.current.started = false
    controls.input.current.shotSequence = 0
    controls.input.current.trackingTarget = null
    controls.input.current.impactFlash = 0
    controls.input.current.impactKind = null
    controls.input.current.impactDirection.set(0, 0, 0)
    controls.selectWeapon('disintegrator')
    radar.current = []
    setTelemetry(initialTelemetry)
    setRadarExpanded(false)
    setActive(false)
    setReady(false)
    setPhase('exterior')
    setSortie(current => current + 1)
  }

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.code === 'Escape' && running) endFlight()
    }
    const onFullscreen = () => setFullscreen(Boolean(document.fullscreenElement))
    window.addEventListener('keydown', onKey)
    document.addEventListener('fullscreenchange', onFullscreen)
    return () => {
      window.removeEventListener('keydown', onKey)
      document.removeEventListener('fullscreenchange', onFullscreen)
    }
  }, [running, endFlight])

  useEffect(() => {
    if (defeated) start.current?.focus({ preventScroll: true })
  }, [defeated])

  const beginFlight = () => {
    if (phase === 'exterior' && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setPhase('entering')
      return
    }
    finishEntry()
  }

  const startLabel = defeated ? 'Nuova sortita' : phase === 'exterior' ? 'Entra in cabina' : phase === 'entering' ? 'Ingresso in cabina' : 'Riprendi'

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
        data-active={running}
        data-phase={phase}
        data-stage={telemetry.stage}
        data-mission={telemetry.mission}
        data-shield={Math.round(telemetry.shield * 100)}
        data-incoming={telemetry.incoming ?? ''}
        data-wave={telemetry.wave}
        data-wave-size={telemetry.waveSize}
        data-launched={telemetry.launched}
        data-remaining={telemetry.remaining}
        data-weapon={controls.weapon}
        data-last-shot={telemetry.shotWeapon ?? ''}
        data-lock-seconds={telemetry.lockRemaining}
        data-lock-id={telemetry.lockTargetId ?? ''}
        data-damage-kind={telemetry.damageKind ?? ''}
        data-damage-sequence={telemetry.damageSequence}
      >
        <GameView
          key={sortie}
          touch={touch}
          input={controls.input}
          radar={radar}
          trackingHud={trackingHud}
          onTelemetry={onTelemetry}
          onShot={onShot}
          onImpact={onImpact}
          onShieldHit={onShieldHit}
          onReady={onReady}
          phase={phase}
          shade={shade}
          onEntered={finishEntry}
        />

        {!ready && <div className="loading" role="status"><i /> INIZIALIZZAZIONE COCKPIT</div>}
        {ready && phase === 'flight' && (
          <>
            <FlightOverlay telemetry={telemetry} active={running} trackingHud={trackingHud} />
            <span className="sr-only" role="status">{fleetStages[telemetry.stage].title}</span>
            <span className="sr-only" role="status">{telemetry.locked ? 'Aggancio automatico' : ''}</span>
            <span className="sr-only" role="status">
              {telemetry.shieldHit > 0 && telemetry.damageKind && (telemetry.damageKind === 'laser' ? 'Scudi colpiti da un laser' : 'Scudi colpiti da un missile')}
            </span>
          </>
        )}
        <div className="entry-shade" ref={shade} aria-hidden="true" />
        {phase === 'flight' && ready && !defeated && (
          <WeaponSelector
            selected={controls.weapon}
            cooldown={telemetry.weapon === controls.weapon ? telemetry.cooldown : 0}
            active={running}
            onSelect={(weapon, fromPointer) => {
              controls.selectWeapon(weapon)
              if (fromPointer) frame.current?.focus({ preventScroll: true })
            }}
          />
        )}
        {phase === 'flight' && ready && !defeated && (
          <div className="radar-station">
            {radarExpanded && (
              <div id="expanded-radar" className="expanded-radar">
                <ExpandedRadar contacts={telemetry.radarContacts} />
              </div>
            )}
            <button
              className="radar-toggle"
              type="button"
              aria-expanded={radarExpanded}
              aria-controls={radarExpanded ? 'expanded-radar' : undefined}
              onClick={event => {
                setRadarExpanded(current => !current)
                if (event.detail > 0) frame.current?.focus({ preventScroll: true })
              }}
            >
              <Radar size={16} aria-hidden="true" /> Radar
            </button>
          </div>
        )}
        {ready && running && telemetry.stage === 'combat' && (
          <button className="touch-fire" type="button" aria-label="Spara" {...controls.fireBindings}>
            <Crosshair size={24} /><span>SPARA</span>
          </button>
        )}
        {ready && running && (
          <div className="touch-flight-controls">
            <button type="button" aria-label="Rollio a sinistra" {...controls.rollLeftBindings}>
              <RotateCcw size={20} />
            </button>
            <button type="button" className="touch-thrust" aria-label="Spinta in avanti" {...controls.thrustBindings}>
              <ChevronsUp size={21} /><span>SPINTA</span>
            </button>
            <button type="button" aria-label="Rollio a destra" {...controls.rollRightBindings}>
              <RotateCw size={20} />
            </button>
          </div>
        )}
        {defeated && (
          <div className="sortie-result" role="status">
            <span>SPACER FUORI COMBATTIMENTO</span>
            <strong>Scudi esauriti</strong>
          </div>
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
            <span><kbd>WASD</kbd> Spinta</span>
            <span><kbd>MOUSE / FRECCE</kbd> Vira</span>
            <span><kbd>Q E</kbd> Rollio</span>
            <span><kbd>SPAZIO</kbd> Spara</span>
          </div>
          <div className="control-guide__touch">Trascina per virare <span>·</span> Tieni premuto Spinta</div>
        </div>
        <div className="sortie-actions">
          {phase === 'flight' && !active && !defeated && (
            <button type="button" className="icon-btn" aria-label="Nuova sortita" onClick={restartSortie}>
              <RotateCcw size={16} />
            </button>
          )}
          <button
            ref={start}
            className={`action${running ? ' action--active' : ''}`}
            type="button"
            disabled={!ready || phase === 'entering'}
            onClick={defeated ? restartSortie : running ? endFlight : beginFlight}
          >
            {running ? <><span className="pause-icon" /> Pausa</> : <>{startLabel} {phase !== 'entering' && <ChevronRight className="action__arrow" size={14} />}</>}
          </button>
        </div>
      </footer>
    </main>
  )
}
