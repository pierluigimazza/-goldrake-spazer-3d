import { useGLTF } from '@react-three/drei'
import { createPortal, useThree } from '@react-three/fiber'
import { Bloom, EffectComposer, FXAA, ToneMapping, Vignette } from '@react-three/postprocessing'
import { ToneMappingMode } from 'postprocessing'
import { useEffect, useLayoutEffect, useMemo, useRef, type ComponentProps, type RefObject } from 'react'
import { Group, Mesh, PMREMGenerator } from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { Actarus } from './Actarus'
import { Combat } from './Combat'
import { CockpitApproach, type CockpitPhase } from './CockpitApproach'
import { FlightCamera, type FlightInputRef } from './flight'
import { Space, SUN_DIRECTION } from './Space'
import { configureWindscreen } from './windscreen'

const cockpitPaths = ['models/cockpit.glb?v=7', 'models/pilot-pod.glb?v=3']
  .map(path => import.meta.env.BASE_URL + path)

interface EntryProps {
  phase: CockpitPhase
  shade: RefObject<HTMLDivElement | null>
  onEntered: () => void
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

function Cockpit({ input, phase, shade, onEntered }: EntryProps & { input: FlightInputRef }) {
  const [{ scene: source }, { scene: podSource }] = useGLTF(cockpitPaths)
  const { camera, scene } = useThree()
  const assembly = useRef<Group>(null)
  const exteriorOnly = useRef<Group>(null)
  const interiorOnly = useRef<Group>(null)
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

  useLayoutEffect(() => configureWindscreen(model), [model])

  useEffect(() => {
    scene.add(camera)
    return () => {
      scene.remove(camera)
    }
  }, [camera, scene])

  return createPortal(
    <>
      <group ref={assembly}>
        <group ref={exteriorOnly}><primitive object={back} /></group>
        <group ref={interiorOnly} visible={false}><primitive object={model} /></group>
        <primitive object={base} />
        <Actarus input={input} />
        <directionalLight position={[2.6, 3.3, 1.0]} intensity={1.2} color="#dbe4ff" />
        <pointLight position={[-0.76, 0.18, -0.83]} color="#74b9ff" intensity={1.85} distance={5} decay={2} />
        <pointLight position={[1.10, 0.30, -2.68]} color="#ffcb9c" intensity={2.2} distance={5} decay={2} />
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

export function Scene({ onReady, phase, shade, onEntered, ...combat }: SceneProps) {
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
      <directionalLight
        position={SUN_DIRECTION.clone().multiplyScalar(15)}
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
      <Space />
      <group visible={phase === 'flight'}><Combat {...combat} /></group>
      <Cockpit input={combat.input} phase={phase} shade={shade} onEntered={onEntered} />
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
