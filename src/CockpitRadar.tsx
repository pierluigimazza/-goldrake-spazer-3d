import { useFrame } from '@react-three/fiber'
import { useLayoutEffect, useRef, type RefObject } from 'react'
import { CanvasTexture, MathUtils, Mesh, MeshStandardMaterial, SRGBColorSpace, type Group, type Material } from 'three'

export interface RadarContact {
  id: number
  kind: 'classico' | 'serpente'
  x: number
  y: number
  z: number
  selected: boolean
  locked: boolean
}

export type RadarFeed = RefObject<readonly RadarContact[]>

const width = 512
const height = 224
const centerX = 162
const centerY = 112
const radiusX = 140
const radiusY = 79
const horizontalScale = 34
const verticalScale = 34
const ink = '#a4f5f0'
const paintInterval = 1 / 12
const colours = { classico: '#85ffe1', serpente: '#ffd087' }

/** +X is right, -Z is ahead and +Y is above, in the pilot's local frame. */
export function radarPosition({ x, y, z }: RadarContact) {
  const horizontal = Math.hypot(x, z)
  const radiusRatio = Math.sqrt(horizontal / (horizontal + horizontalScale))
  const scale = horizontal ? radiusRatio / horizontal : 0
  return {
    x: x * scale,
    z: z * scale,
    altitude: y / Math.max(verticalScale, Math.abs(y) + 10),
    distance: Math.hypot(x, y, z),
  }
}

export function radarDirection({ x, y, z }: RadarContact) {
  let heading = z < 0 ? 'PRUA' : 'POPPA'
  if (Math.abs(z) < Math.max(1.25, Math.abs(x) * 0.1)) heading = 'TRAVERSO'
  if (Math.hypot(x, z) < 1.25) heading = 'VERTICALE'
  const altitude = y > 1.2 ? 'SOPRA' : y < -1.2 ? 'SOTTO' : 'IN QUOTA'
  return { heading, altitude }
}

function canvas() {
  const element = document.createElement('canvas')
  element.width = width
  element.height = height
  return element
}

function label(context: CanvasRenderingContext2D, value: string, x: number, y: number, size: number, color: string) {
  context.fillStyle = color
  context.font = `600 ${size}px "IBM Plex Mono", monospace`
  context.fillText(value, x, y)
}

function paintFace(context: CanvasRenderingContext2D) {
  const gradient = context.createLinearGradient(0, 0, 0, height)
  gradient.addColorStop(0, '#0b2932')
  gradient.addColorStop(1, '#040d16')
  context.fillStyle = gradient
  context.fillRect(0, 0, width, height)

  context.lineWidth = 2
  context.strokeStyle = '#2c6878'
  context.strokeRect(4, 4, width - 8, height - 8)
  context.strokeStyle = '#2d5969'
  context.beginPath()
  context.moveTo(325, 21)
  context.lineTo(325, 203)
  context.stroke()

  for (const ring of [1 / 3, 2 / 3, 1]) {
    context.strokeStyle = ring === 1 ? '#528b94' : '#255360'
    context.beginPath()
    context.ellipse(centerX, centerY, radiusX * ring, radiusY * ring, 0, 0, Math.PI * 2)
    context.stroke()
  }

  context.strokeStyle = '#336675'
  context.beginPath()
  context.moveTo(centerX - radiusX, centerY)
  context.lineTo(centerX + radiusX, centerY)
  context.moveTo(centerX, centerY - radiusY)
  context.lineTo(centerX, centerY + radiusY)
  for (let tick = 0; tick < 24; tick++) {
    const angle = tick * Math.PI / 12
    const length = tick % 3 === 0 ? 8 : 4
    const x = Math.sin(angle)
    const y = Math.cos(angle)
    context.moveTo(centerX + x * radiusX, centerY + y * radiusY)
    context.lineTo(centerX + x * (radiusX + length), centerY + y * (radiusY + length))
  }
  context.stroke()

  context.fillStyle = ink
  context.beginPath()
  context.moveTo(centerX, centerY - 12)
  context.lineTo(centerX + 8, centerY + 9)
  context.lineTo(centerX, centerY + 5)
  context.lineTo(centerX - 8, centerY + 9)
  context.closePath()
  context.fill()

  context.textAlign = 'center'
  label(context, 'PRUA', centerX, 20, 17, '#8cd7d8')
  label(context, 'POPPA', centerX, 217, 17, '#8cd7d8')
  context.textAlign = 'left'
  label(context, 'RADAR VEGA', 338, 31, 23, ink)
}

function glyph(context: CanvasRenderingContext2D, contact: RadarContact) {
  const { x, z, altitude } = radarPosition(contact)
  const screenX = centerX + x * radiusX
  const baseY = centerY + z * radiusY
  const screenY = MathUtils.clamp(baseY - altitude * 42, 24, 200)
  const colour = colours[contact.kind]
  const marker = contact.selected ? 11 : 8

  if (Math.abs(screenY - baseY) > 3) {
    context.strokeStyle = colour
    context.globalAlpha = 0.8
    context.lineWidth = 3
    context.beginPath()
    context.moveTo(screenX, baseY)
    context.lineTo(screenX, screenY)
    context.moveTo(screenX - 5, baseY)
    context.lineTo(screenX + 5, baseY)
    context.stroke()
    context.globalAlpha = 1
  }

  context.fillStyle = colour
  context.strokeStyle = '#03151c'
  context.lineWidth = 2.5
  context.beginPath()
  if (contact.kind === 'serpente') {
    context.moveTo(screenX, screenY - marker)
    context.lineTo(screenX + marker, screenY)
    context.lineTo(screenX, screenY + marker)
    context.lineTo(screenX - marker, screenY)
    context.closePath()
  } else {
    context.arc(screenX, screenY, marker, 0, Math.PI * 2)
  }
  context.stroke()
  context.fill()

  if (contact.selected) {
    context.strokeStyle = contact.locked ? '#fff1b2' : '#dcffff'
    context.lineWidth = 3
    context.strokeRect(screenX - 15, screenY - 15, 30, 30)
  }
}

function trackedContact(contacts: readonly RadarContact[]) {
  const selected = contacts.find(contact => contact.selected)
  if (selected) return selected
  let closest: RadarContact | undefined
  let minRange = Infinity
  for (const contact of contacts) {
    const distance = Math.hypot(contact.x, contact.y, contact.z)
    if (distance < minRange) {
      closest = contact
      minRange = distance
    }
  }
  return closest
}

function paintRadar(
  context: CanvasRenderingContext2D,
  face: HTMLCanvasElement,
  contacts: readonly RadarContact[],
  tracked = trackedContact(contacts),
) {
  context.drawImage(face, 0, 0)
  for (const contact of contacts) {
    if (!contact.selected) glyph(context, contact)
  }
  if (tracked?.selected) glyph(context, tracked)

  label(context, `CONTATTI ${String(contacts.length).padStart(2, '0')}`, 338, 59, 19, '#8ed2d3')
  if (!tracked) {
    label(context, 'SCANSIONE', 338, 112, 26, ink)
    return
  }

  const { heading, altitude } = radarDirection(tracked)
  const { distance } = radarPosition(tracked)
  label(context, tracked.kind.toUpperCase(), 338, 96, 28, colours[tracked.kind])
  label(context, heading, 338, 126, 26, ink)
  label(context, altitude, 338, 155, 26, ink)
  label(context, `${Math.round(distance * 10)} m`, 338, 193, 26, '#d3f0ef')
  if (tracked.locked) label(context, 'LOCK', 446, 195, 21, '#fff1b2')
}

export function ExpandedRadar({ contacts }: { contacts: readonly RadarContact[] }) {
  const screen = useRef<HTMLCanvasElement>(null)
  const face = useRef<HTMLCanvasElement>(null)
  const tracked = trackedContact(contacts)
  let description = `Radar Vega. ${contacts.length} ${contacts.length === 1 ? 'contatto' : 'contatti'}.`
  if (tracked) {
    const { heading, altitude } = radarDirection(tracked)
    const { distance } = radarPosition(tracked)
    description += ` Minidisco ${tracked.kind}, ${heading.toLowerCase()}, ${altitude.toLowerCase()}, ${Math.round(distance * 10)} metri.`
    if (tracked.locked) description += ' Agganciato.'
  }

  useLayoutEffect(() => {
    const context = screen.current?.getContext('2d')
    if (!context) return
    if (!face.current) {
      const background = canvas()
      const backgroundContext = background.getContext('2d')
      if (!backgroundContext) return
      paintFace(backgroundContext)
      face.current = background
    }
    paintRadar(context, face.current, contacts, tracked)
  }, [contacts, tracked])

  return (
    <canvas
      aria-label={description}
      className="expanded-radar__canvas"
      height={height}
      ref={screen}
      role="img"
      width={width}
    />
  )
}

interface RadarDisplay {
  context: CanvasRenderingContext2D
  face: HTMLCanvasElement
  texture: CanvasTexture
  last: readonly RadarContact[]
  elapsed: number
}

interface CockpitRadarProps {
  cockpit: Group
  feed: RadarFeed
}

export function CockpitRadar({ cockpit, feed }: CockpitRadarProps) {
  const display = useRef<RadarDisplay | null>(null)

  useLayoutEffect(() => {
    const screen = canvas()
    const face = canvas()
    const context = screen.getContext('2d')
    const faceContext = face.getContext('2d')
    if (!context || !faceContext) return

    paintFace(faceContext)
    paintRadar(context, face, feed.current)
    const texture = new CanvasTexture(screen)
    texture.name = 'Radar console Vega'
    texture.colorSpace = SRGBColorSpace
    // The exported glTF display UV puts texture row zero at the top.
    texture.flipY = false
    texture.anisotropy = 4

    const original: { mesh: Mesh; material: Mesh['material'] }[] = []
    let activeMaterial: MeshStandardMaterial | undefined
    const apply = (material: Material) => {
      if (!(material instanceof MeshStandardMaterial) || material.name !== 'Display · energy') return material
      if (!activeMaterial) {
        activeMaterial = material.clone()
        activeMaterial.name = 'Radar · console Vega'
        activeMaterial.emissiveMap = texture
        activeMaterial.emissiveIntensity = 1.65
        activeMaterial.needsUpdate = true
      }
      return activeMaterial
    }
    cockpit.traverse(object => {
      if (!(object instanceof Mesh)) return
      const current = object.material
      const mapped = Array.isArray(current) ? current.map(apply) : apply(current)
      const changed = Array.isArray(current)
        ? Array.isArray(mapped) && current.some((material, index) => material !== mapped[index])
        : current !== mapped
      if (!changed) return
      original.push({ mesh: object, material: current })
      object.material = mapped
    })

    if (original.length > 0) display.current = { context, face, texture, last: feed.current, elapsed: 0 }
    return () => {
      display.current = null
      for (const { mesh, material } of original) mesh.material = material
      activeMaterial?.dispose()
      texture.dispose()
    }
  }, [cockpit, feed])

  useFrame((_, delta) => {
    const state = display.current
    if (!state) return
    state.elapsed += delta
    if (state.last === feed.current || state.elapsed < paintInterval) return
    state.last = feed.current
    state.elapsed = 0
    paintRadar(state.context, state.face, state.last)
    state.texture.needsUpdate = true
  })

  return null
}
