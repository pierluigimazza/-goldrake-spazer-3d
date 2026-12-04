import { Suspense, useLayoutEffect, useMemo, useRef } from 'react'
import { useGLTF, useTexture } from '@react-three/drei'
import { useFrame, useThree } from '@react-three/fiber'
import {
  AdditiveBlending,
  BackSide,
  Color,
  DoubleSide,
  DynamicDrawUsage,
  Object3D,
  Quaternion,
  SRGBColorSpace,
  Vector3,
  type Group,
  type InstancedMesh,
  type Mesh,
} from 'three'

export const SUN_DIRECTION = new Vector3(-0.78, 0.55, 0.38).normalize()
const STAR_DIRECTION = new Vector3(-0.64, 0.28, -1).normalize()
const PLANET = new Vector3(66, 19, -147)
const PLANET_RADIUS = 43
const MOON = new Vector3(-51, 24, -182)
const MAP_ROOT = `${import.meta.env.BASE_URL}textures/`
const ASTEROID_MODEL = `${import.meta.env.BASE_URL}models/asteroids.glb`

const skyVertex = /* glsl */ `
  varying vec3 vDirection;
  void main() {
    vDirection = position;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`

const skyFragment = /* glsl */ `
  uniform sampler2D uNebula;
  varying vec3 vDirection;
  void main() {
    vec3 ray = normalize(vDirection);
    vec2 uv = vec2(atan(ray.x, -ray.z) / 6.28318530718 + 0.5,
      asin(clamp(ray.y, -1.0, 1.0)) / 3.14159265359 + 0.5);
    gl_FragColor = vec4(texture2D(uNebula, uv).rgb, 1.0);
    #include <colorspace_fragment>
  }
`

const sphereVertex = /* glsl */ `
  varying vec3 vWorld;
  varying vec3 vNormal;
  varying vec2 vUv;
  void main() {
    vec4 world = modelMatrix * vec4(position, 1.0);
    vWorld = world.xyz;
    vNormal = normalize(mat3(modelMatrix) * normal);
    vUv = uv;
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`

const planetFragment = /* glsl */ `
  uniform sampler2D uClouds;
  uniform vec3 uSun;
  uniform float uCloudDrift;
  uniform float uDesaturate;
  varying vec3 vWorld;
  varying vec3 vNormal;
  varying vec2 vUv;
  void main() {
    vec3 n = normalize(vNormal);
    vec3 toEye = normalize(cameraPosition - vWorld);
    vec3 clouds = texture2D(uClouds, vec2(fract(vUv.x + uCloudDrift), vUv.y)).rgb;
    float average = dot(clouds, vec3(0.24, 0.69, 0.07));
    clouds = mix(clouds, average * vec3(0.74, 0.81, 0.98), uDesaturate);
    float sun = dot(n, uSun);
    float light = smoothstep(-0.22, 0.89, sun);
    float rim = pow(1.0 - max(0.0, dot(n, toEye)), 3.4);
    vec3 lightColor = mix(vec3(0.12, 0.15, 0.29), vec3(1.42, 1.23, 1.11), light);
    vec3 horizon = mix(vec3(0.043, 0.076, 0.16), vec3(0.25, 0.50, 0.97), light);
    vec3 color = clouds * lightColor + rim * horizon * (1.0 - 0.82 * uDesaturate);
    gl_FragColor = vec4(color, 1.0);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`

const atmosphereFragment = /* glsl */ `
  uniform vec3 uSun;
  uniform vec3 uCenter;
  varying vec3 vWorld;
  varying vec3 vNormal;
  void main() {
    vec3 n = normalize(vNormal);
    vec3 eyeRay = normalize(cameraPosition - vWorld);
    float impact = length(cross(eyeRay, vWorld - uCenter));
    float height = max(0.0, (impact - 43.0) / 1.505);
    float sunset = smoothstep(-0.32, 0.78, dot(n, uSun));
    float glow = exp(-3.2 * height) * (1.0 - smoothstep(0.65, 1.0, height))
      * (0.31 + 0.69 * sunset);
    vec3 air = mix(vec3(0.12, 0.15, 0.45), vec3(0.22, 0.58, 1.04), sunset);
    gl_FragColor = vec4(air, glow * 0.91);
    #include <colorspace_fragment>
  }
`

const ringVertex = /* glsl */ `
  varying vec3 vWorld;
  varying vec2 vRing;
  void main() {
    vec4 world = modelMatrix * vec4(position, 1.0);
    vWorld = world.xyz;
    vRing = position.xy;
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`

const ringFragment = /* glsl */ `
  uniform vec3 uSun;
  uniform vec3 uCenter;
  varying vec3 vWorld;
  varying vec2 vRing;
  float ringLane(float t, float frequency, float shift) {
    float resolved = 1.0 - smoothstep(0.8, 2.8, fwidth(t) * frequency);
    return sin(t * frequency + shift) * resolved;
  }
  void main() {
    vec3 local = vWorld - uCenter;
    float radius = length(vRing);
    float t = (radius - 51.0) / 29.0;
    float underRing = smoothstep(0.0, 0.075, t) * (1.0 - smoothstep(0.84, 1.0, t));
    float lanes = 0.55 + 0.24 * ringLane(t, 85.0, 0.0) + 0.11 * ringLane(t, 170.0, 1.0)
      + 0.095 * ringLane(t, 365.0, 0.0) + 0.06 * ringLane(t, 603.0, 0.0);
    float innerGap = (t - 0.61) / 0.022;
    float outerGap = (t - 0.88) / 0.017;
    float cassini = 1.0 - 0.93 * exp(-innerGap * innerGap);
    float gap = 1.0 - 0.84 * exp(-outerGap * outerGap);
    float density = underRing * lanes * cassini * gap;
    float closest = max(0.0, -dot(local, uSun));
    float shadow = smoothstep(41.8, 44.7, length(local + closest * uSun));
    vec3 frost = mix(vec3(0.17, 0.22, 0.35), vec3(0.84, 0.61, 0.46),
      0.48 + 0.28 * sin(t * 12.0 + 0.9) + 0.14 * sin(t * 69.0));
    gl_FragColor = vec4(frost * (0.29 + 0.71 * shadow), density * 0.74);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`

const starVertex = /* glsl */ `
  uniform float uDpr;
  attribute vec3 aTint;
  attribute float aSize;
  varying vec3 vTint;
  varying float vSize;
  void main() {
    vTint = aTint;
    vSize = aSize;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    gl_PointSize = aSize * uDpr;
  }
`

const starFragment = /* glsl */ `
  varying vec3 vTint;
  varying float vSize;
  void main() {
    vec2 p = (gl_PointCoord - 0.5) * 2.0;
    float r = length(p);
    float core = exp(-5.4 * r * r) * (1.0 - smoothstep(0.67, 1.0, r));
    float spokes = exp(-9.0 * min(abs(p.x), abs(p.y))) * exp(-3.2 * r)
      * smoothstep(4.0, 11.0, vSize);
    gl_FragColor = vec4(vTint, core + 0.19 * spokes);
    #include <colorspace_fragment>
  }
`

const glareVertex = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`

const glareFragment = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vec2 p = (vUv - 0.5) * 2.0;
    float r = length(p);
    float corona = exp(-9.5 * r) * (1.0 - smoothstep(0.18, 1.0, r));
    float spike = exp(-97.0 * abs(p.y) - 4.7 * abs(p.x)) * (1.0 - smoothstep(0.0, 1.0, r));
    float ray = exp(-103.0 * abs(p.x) - 10.1 * abs(p.y)) * (1.0 - smoothstep(0.0, 1.0, r));
    float core = 1.0 - smoothstep(0.010, 0.020, r);
    vec3 color = vec3(0.50, 0.61, 0.95) * corona * 0.76
      + vec3(1.19, 0.75, 0.47) * (0.15 * spike + 0.18 * ray)
      + vec3(4.5, 3.4, 2.5) * core;
    gl_FragColor = vec4(color, 1.0);
    #include <colorspace_fragment>
  }
`

function seededRandom(seed: number) {
  let value = seed >>> 0
  return () => {
    value = (Math.imul(value, 1664525) + 1013904223) >>> 0
    return value / 0x100000000
  }
}

function Stars() {
  const dpr = useThree((state) => state.viewport.dpr)
  const stars = useMemo(() => {
    const count = 4700
    const random = seededRandom(4814)
    const colors = [new Color('#a4c1ed'), new Color('#e3dfe9'), new Color('#ffe0bd')]
    const position = new Float32Array(count * 3)
    const tint = new Float32Array(count * 3)
    const size = new Float32Array(count)
    for (let i = 0; i < count; i++) {
      const lon = random() * Math.PI * 2
      const y = 2 * random() - 1
      const cosLat = Math.sqrt(1 - y * y)
      const radius = 405 + 13 * random()
      position.set([radius * cosLat * Math.cos(lon), radius * y, radius * cosLat * Math.sin(lon)], i * 3)
      const brightness = random() ** 3.5
      const shade = colors[Math.floor(random() * colors.length)]
      const value = 0.09 + 0.78 * brightness
      tint.set([shade.r * value, shade.g * value, shade.b * value], i * 3)
      size[i] = 0.92 + 2.4 * brightness + (i % 137 === 0 ? 6.5 : 0)
    }
    return { position, tint, size }
  }, [])

  return (
    <points frustumCulled={false} renderOrder={-6}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[stars.position, 3]} />
        <bufferAttribute attach="attributes-aTint" args={[stars.tint, 3]} />
        <bufferAttribute attach="attributes-aSize" args={[stars.size, 1]} />
      </bufferGeometry>
      <shaderMaterial
        vertexShader={starVertex}
        fragmentShader={starFragment}
        uniforms={{ uDpr: { value: dpr } }}
        transparent
        toneMapped={false}
        depthWrite={false}
        blending={AdditiveBlending}
      />
    </points>
  )
}

function DistantSky() {
  const sky = useRef<Group>(null)
  const nebula = useTexture(`${MAP_ROOT}nebula.webp`)
  useLayoutEffect(() => {
    nebula.colorSpace = SRGBColorSpace
    nebula.needsUpdate = true
  }, [nebula])
  const starPosition = useMemo(() => STAR_DIRECTION.clone().multiplyScalar(335), [])
  const starRotation = useMemo(() => new Quaternion().setFromUnitVectors(
    new Vector3(0, 0, 1), STAR_DIRECTION.clone().negate(),
  ), [])

  useFrame(({ camera }) => {
    if (sky.current) camera.getWorldPosition(sky.current.position)
  })

  return (
    <group ref={sky}>
      <mesh renderOrder={-100} frustumCulled={false}>
        <sphereGeometry args={[450, 36, 20]} />
        <shaderMaterial
          vertexShader={skyVertex}
          fragmentShader={skyFragment}
          uniforms={{ uNebula: { value: nebula } }}
          side={BackSide}
          toneMapped={false}
          depthWrite={false}
          depthTest={false}
        />
      </mesh>
      <Stars />
      <mesh position={starPosition} quaternion={starRotation} renderOrder={-5}>
        <planeGeometry args={[92, 92]} />
        <shaderMaterial
          vertexShader={glareVertex}
          fragmentShader={glareFragment}
          transparent
          depthWrite={false}
          toneMapped={false}
          blending={AdditiveBlending}
        />
      </mesh>
    </group>
  )
}

function OrbitingWorlds() {
  const [clouds, craterMap] = useTexture([`${MAP_ROOT}gas-giant.webp`, `${MAP_ROOT}icy-moon.webp`])
  useLayoutEffect(() => {
    for (const texture of [clouds, craterMap]) {
      texture.colorSpace = SRGBColorSpace
      texture.anisotropy = 4
      texture.needsUpdate = true
    }
  }, [clouds, craterMap])
  const planetaryUniforms = useMemo(() => ({
    uClouds: { value: clouds },
    uSun: { value: SUN_DIRECTION },
    uCloudDrift: { value: 0.37 },
    uDesaturate: { value: 0 },
  }), [clouds])
  const moonUniforms = useMemo(() => ({
    uClouds: { value: craterMap },
    uSun: { value: SUN_DIRECTION },
    uCloudDrift: { value: 0.0 },
    uDesaturate: { value: 0.95 },
  }), [craterMap])
  const ringRotation = useMemo(() => new Quaternion().setFromUnitVectors(
    new Vector3(0, 0, 1), new Vector3(0.22, 0.92, 0.32).normalize(),
  ), [])
  const planetRotation = useMemo(() => ringRotation.clone().multiply(
    new Quaternion().setFromUnitVectors(new Vector3(0, 1, 0), new Vector3(0, 0, 1)),
  ), [ringRotation])

  useFrame(({ clock }) => {
    planetaryUniforms.uCloudDrift.value = 0.37 + clock.elapsedTime * 0.00055
  })

  return (
    <>
      <mesh position={PLANET} quaternion={planetRotation}>
        <sphereGeometry args={[PLANET_RADIUS, 112, 80]} />
        <shaderMaterial vertexShader={sphereVertex} fragmentShader={planetFragment} uniforms={planetaryUniforms} />
      </mesh>
      <mesh position={PLANET} renderOrder={-4}>
        <sphereGeometry args={[PLANET_RADIUS * 1.035, 96, 64]} />
        <shaderMaterial
          vertexShader={sphereVertex}
          fragmentShader={atmosphereFragment}
          uniforms={{ uSun: { value: SUN_DIRECTION }, uCenter: { value: PLANET } }}
          side={BackSide}
          transparent
          toneMapped={false}
          depthWrite={false}
          blending={AdditiveBlending}
        />
      </mesh>
      <mesh position={PLANET} quaternion={ringRotation} renderOrder={-3}>
        <ringGeometry args={[51, 80, 192, 3]} />
        <shaderMaterial
          vertexShader={ringVertex}
          fragmentShader={ringFragment}
          uniforms={{ uSun: { value: SUN_DIRECTION }, uCenter: { value: PLANET } }}
          side={DoubleSide}
          transparent
          forceSinglePass
          depthWrite={false}
        />
      </mesh>
      <mesh position={MOON} rotation={[0.26, 0.8, -0.5]}>
        <sphereGeometry args={[7.3, 48, 32]} />
        <shaderMaterial vertexShader={sphereVertex} fragmentShader={planetFragment} uniforms={moonUniforms} />
      </mesh>
    </>
  )
}

const ROCK_COUNTS = [8, 8, 28, 28]
const ROCK_NAMES = ['Asteroid_01', 'Asteroid_02', 'Asteroid_03', 'Asteroid_04']
const HERO_ROCKS = [
  [-16, -4.4, -27, 3.05],
  [13.4, -6.8, -23.5, 2.7],
  [-23.8, 3.2, -40, 2.35],
  [19.9, -1.55, -34, 1.52],
  [-10.2, -4.7, -39, 1.14],
  [40, -3.2, -45, 2.62],
  [-30, -10.3, -54, 2.45],
  [31, 8.3, -76, 2.08],
]

function AsteroidBelt() {
  const { nodes } = useGLTF(ASTEROID_MODEL)
  const meshes = useRef<(InstancedMesh | null)[]>([])
  const transform = useMemo(() => new Object3D(), [])
  const rocks = useMemo(() => {
    const random = seededRandom(9217)
    return ROCK_NAMES.map((_, group) => Array.from({ length: ROCK_COUNTS[group] }, (_, index) => {
      const heroIndex = index * ROCK_NAMES.length + group
      const z = -44 - random() * 100
      const x = (random() - 0.5) * 185
      const y = -8.5 + 0.066 * x + (random() - 0.5) * 25
      const size = 0.26 + random() ** 2.9 * 2.43
      const location = HERO_ROCKS[heroIndex] ?? [x, y, z, size]
      return { location, spin: random() * 0.15 + 0.045, phase: random() * 30 }
    }))
  }, [])

  const models = ROCK_NAMES.map((name) => nodes[name] as Mesh)
  useFrame(({ clock }) => {
    const time = clock.elapsedTime
    for (let group = 0; group < models.length; group++) {
      const mesh = meshes.current[group]
      if (!mesh) continue
      for (let i = 0; i < rocks[group].length; i++) {
        const { location: [x, y, z, size], phase, spin } = rocks[group][i]
        transform.position.set(x + Math.sin(time * 0.13 + phase) * 0.55,
          y + Math.sin(time * 0.17 + phase) * 0.23, z)
        transform.rotation.set(phase + time * spin * 0.63, time * spin + phase, phase * 0.62)
        transform.scale.setScalar(size)
        transform.updateMatrix()
        mesh.setMatrixAt(i, transform.matrix)
      }
      mesh.instanceMatrix.needsUpdate = true
    }
  })

  return (
    <group>
      {models.map((model, index) => model && (
        <instancedMesh
          key={model.name}
          ref={(mesh) => {
            meshes.current[index] = mesh
            mesh?.instanceMatrix.setUsage(DynamicDrawUsage)
          }}
          args={[model.geometry, model.material, ROCK_COUNTS[index]]}
          frustumCulled={false}
        />
      ))}
    </group>
  )
}

export function Space() {
  return (
    <>
      <DistantSky />
      <OrbitingWorlds />
      <Suspense fallback={null}>
        <AsteroidBelt />
      </Suspense>
    </>
  )
}
