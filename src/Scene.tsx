import { useGLTF } from '@react-three/drei'
import { createPortal, useFrame, useThree } from '@react-three/fiber'
import { Bloom, EffectComposer, FXAA, ToneMapping, Vignette } from '@react-three/postprocessing'
import { ToneMappingMode } from 'postprocessing'
import { useEffect, useLayoutEffect, useMemo, useRef, type ComponentProps, type RefObject } from 'react'
import { Color, Group, Mesh, MeshStandardMaterial, Object3D, PMREMGenerator, type DirectionalLight, type PointLight } from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { Actarus } from './Actarus'
import { Combat } from './Combat'
import { CockpitApproach, type CockpitPhase } from './CockpitApproach'
import { CockpitRadar, type RadarFeed } from './CockpitRadar'
import { FlightCamera, type FlightInputRef } from './flight'
import { Space, SUN_DIRECTION } from './Space'
import { configureWindscreen } from './windscreen'

const cockpitPaths = ['models/cockpit.glb?v=7', 'models/pilot-pod.glb?v=3']
  .map(path => import.meta.env.BASE_URL + path)
const exteriorLamp = { left: new Color('#74b9ff'), right: new Color('#ffcb9c') }
const interiorLamp = { left: new Color('#658fc2'), right: new Color('#92b4df') }
const impactColor = { laser: new Color('#66bcff'), missile: new Color('#ff8b42') }

interface EntryProps {
  phase: CockpitPhase
  shade: RefObject<HTMLDivElement | null>
  onEntered: () => void
  radar: RadarFeed
}

function Reflections() {
  const { gl, scene } = useThree()

  useEffect(() => {
    const room = new RoomEnvironment()
    const generator = new PMREMGenerator(gl)
    const environment = generator.fromScene(room, 0.075, 0.1, 100, { size: 128 })
    scene.environment = environment.texture
    scene.environmentIntensity = 0.55
    room.dispose()
    generator.dispose()

    return () => {
      scene.environment = null
      environment.dispose()
    }
  }, [gl, scene])

  return null
}

function Sunlight() {
  const light = useRef<DirectionalLight>(null)
  const target = useMemo(() => new Object3D(), [])

  useFrame(({ camera }) => {
    if (!light.current) return
    // Keep the shadow volume centered on the Spacer without changing the sun direction.
    camera.getWorldPosition(target.position)
    light.current.position.copy(target.position).addScaledVector(SUN_DIRECTION, 15)
  }, -70)

  return (
    <>
      <primitive object={target} />
      <directionalLight
        ref={light}
        target={target}
        color="#ffd5ca"
        intensity={2.0}
        castShadow
        shadow-mapSize={[512, 512]}
        shadow-camera-left={-6}
        shadow-camera-right={6}
        shadow-camera-top={6}
        shadow-camera-bottom={-6}
        shadow-camera-near={1}
        shadow-camera-far={47}
        shadow-normalBias={0.018}
        shadow-bias={-0.00015}
      />
    </>
  )
}

function dimCabinSurfaces(assembly: Group, exposure: { value: number }) {
  const originals: { mesh: Mesh; material: Mesh['material'] }[] = []
  const materials = new Map<MeshStandardMaterial, MeshStandardMaterial>()

  assembly.traverse((object) => {
    if (!(object instanceof Mesh)) return
    const material = object.material
    const list = Array.isArray(material) ? material : [material]
    const adjusted = list.map((source) => {
      if (!(source instanceof MeshStandardMaterial) || source.transparent
        || source.name === 'Display · energy' || source.name === 'Radar · console Vega') return source

      const cached = materials.get(source)
      if (cached) return cached

      const dimmed = source.clone()
      // Only attenuate reflected light on cabin surfaces. Keep emissive instruments illuminated.
      dimmed.onBeforeCompile = (shader) => {
        shader.uniforms.uCabinExposure = exposure
        shader.fragmentShader = shader.fragmentShader
          .replace('#include <common>', '#include <common>\nuniform float uCabinExposure;')
          .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
            reflectedLight.directDiffuse *= uCabinExposure;
            reflectedLight.directSpecular *= uCabinExposure;
            reflectedLight.indirectDiffuse *= uCabinExposure;
            reflectedLight.indirectSpecular *= uCabinExposure;
          `)
      }
      materials.set(source, dimmed)
      return dimmed
    })
    if (list.every((entry, index) => entry === adjusted[index])) return

    originals.push({ mesh: object, material })
    object.material = Array.isArray(material) ? adjusted : adjusted[0]
  })

  return () => {
    for (const { mesh, material } of originals) mesh.material = material
    for (const material of materials.values()) material.dispose()
  }
}

function Cockpit({ input, phase, shade, onEntered, radar }: EntryProps & { input: FlightInputRef }) {
  const [{ scene: source }, { scene: podSource }] = useGLTF(cockpitPaths)
  const { camera, scene } = useThree()
  const assembly = useRef<Group>(null)
  const exteriorOnly = useRef<Group>(null)
  const interiorOnly = useRef<Group>(null)
  const leftLamp = useRef<PointLight>(null)
  const rightLamp = useRef<PointLight>(null)
  const shieldLamp = useRef<PointLight>(null)
  const exposure = useMemo(() => ({ value: 1 }), [])
  const inside = useRef(false)
  const reducedMotion = useMemo(() => window.matchMedia('(prefers-reduced-motion: reduce)'), [])
  const model = useMemo(() => {
    const clone = source.clone(true)
    clone.traverse((object) => {
      if (!(object instanceof Mesh)) return
      const materials = Array.isArray(object.material) ? object.material : [object.material]
      object.receiveShadow = !materials.some(material => material.transparent || /display|emiss/i.test(material.name))
      object.castShadow = object.receiveShadow
    })
    return clone
  }, [source])

  const { base, back } = useMemo(() => {
    const pod = podSource.clone(true)
    const rear = pod.getObjectByName('PodBack')
    if (!rear || !pod.getObjectByName('PodBase')) {
      throw new Error('Parti del modulo di pilotaggio mancanti')
    }

    pod.traverse((object) => {
      if (!(object instanceof Mesh)) return
      object.castShadow = true
      object.receiveShadow = true
    })
    const back = new Group()
    back.attach(rear)
    return { base: pod, back }
  }, [podSource])

  useLayoutEffect(() => {
    const restoreOptics = configureWindscreen(model)
    const restoreLighting = assembly.current && dimCabinSurfaces(assembly.current, exposure)
    return () => {
      restoreLighting?.()
      restoreOptics()
    }
  }, [model, base, back, exposure])

  useEffect(() => {
    scene.add(camera)
    return () => {
      scene.remove(camera)
    }
  }, [camera, scene])

  useFrame(() => {
    const lit = interiorOnly.current?.visible === true
    const left = leftLamp.current
    const right = rightLamp.current
    if (inside.current !== lit && left && right) {
      const color = lit ? interiorLamp : exteriorLamp
      inside.current = lit
      exposure.value = lit ? 0.52 : 1
      left.color.copy(color.left)
      left.intensity = lit ? 0.92 : 1.85
      left.distance = lit ? 2.8 : 5
      right.color.copy(color.right)
      right.intensity = lit ? 0.68 : 2.2
      right.distance = lit ? 2.8 : 5
    }

    const impact = shieldLamp.current
    if (!impact) return

    const { impactFlash, impactKind, impactDirection } = input.current
    impact.intensity = 0
    if (!lit || !impactKind || impactFlash <= 0) return

    impact.position.set(
      0.28 + 0.75 * impactDirection.x,
      -0.02 + 0.34 * impactDirection.y,
      -1.38 + 0.58 * impactDirection.z,
    )
    impact.color.copy(impactColor[impactKind])
    const peak = impactKind === 'missile' ? 5.3 : 3.8
    impact.intensity = peak * impactFlash * (reducedMotion.matches ? 0.36 : 1)
  })

  return createPortal(
    <>
      <group ref={assembly}>
        <group ref={exteriorOnly}><primitive object={back} /></group>
        <group ref={interiorOnly} visible={false}>
          <primitive object={model} />
          <CockpitRadar cockpit={model} feed={radar} />
        </group>
        <primitive object={base} />
        <Actarus input={input} />
        <directionalLight position={[2.6, 3.3, 1.0]} intensity={1.2} color="#dbe4ff" />
        <pointLight ref={leftLamp} position={[-0.76, 0.18, -0.83]} color={exteriorLamp.left} intensity={1.85} distance={5} decay={2} />
        <pointLight ref={rightLamp} position={[1.10, 0.30, -2.68]} color={exteriorLamp.right} intensity={2.2} distance={5} decay={2} />
        <pointLight ref={shieldLamp} name="LuceImpattoScudi" intensity={0} distance={2.7} decay={2} />
      </group>
      <CockpitApproach
        phase={phase}
        assembly={assembly}
        exteriorOnly={exteriorOnly}
        interiorOnly={interiorOnly}
        shade={shade}
        onEntered={onEntered}
      />
    </>,
    camera,
  )
}

type SceneProps = ComponentProps<typeof Combat> & EntryProps & { onReady: () => void }

export function Scene({ onReady, phase, shade, onEntered, radar, ...combat }: SceneProps) {
  const { gl } = useThree()
  const hdr = gl.extensions.has('EXT_color_buffer_float')

  useEffect(() => {
    onReady()
  }, [onReady])

  return (
    <>
      <color attach="background" args={['#040713']} />
      {phase === 'flight' && <FlightCamera input={combat.input} />}
      {hdr && <Reflections />}
      <hemisphereLight args={['#a4bfed', '#32213c', 0.42]} />
      <Sunlight />
      <Space />
      <group visible={phase === 'flight'}><Combat {...combat} /></group>
      <Cockpit input={combat.input} phase={phase} shade={shade} onEntered={onEntered} radar={radar} />
      {hdr && (
        <EffectComposer multisampling={0} enableNormalPass={false}>
          <Bloom mipmapBlur levels={5} intensity={0.46} luminanceThreshold={1.04} luminanceSmoothing={0.32} />
          <ToneMapping mode={ToneMappingMode.ACES_FILMIC} />
          <Vignette offset={0.13} darkness={0.44} />
          <FXAA />
        </EffectComposer>
      )}
    </>
  )
}
