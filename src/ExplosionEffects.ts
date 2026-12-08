import {
  AdditiveBlending, Color, DynamicDrawUsage, Group, InstancedBufferAttribute, InstancedMesh,
  MathUtils, MeshBasicMaterial, NormalBlending, Object3D, OctahedronGeometry, PlaneGeometry,
  Quaternion, ShaderMaterial, Vector3, type Blending,
} from 'three'

const burstSlots = 12
const plumeSlots = 72
const debrisSlots = 256
const up = new Vector3(0, 1, 0)
const firstHeat = new Color(4.0, 2.85, 1.37)
const lastHeat = new Color(2.4, 0.30, 0.07)

// Give each billboard a world-space position and size while keeping its face readable at any bank angle.
const billboardVertex = /* glsl */ `
  attribute vec4 aEffect;
  varying vec2 vPoint;
  varying vec4 vEffect;

  void main() {
    vec4 center = modelViewMatrix * instanceMatrix[3];
    vec2 size = vec2(length(instanceMatrix[0].xyz), length(instanceMatrix[1].xyz));
    center.xy += position.xy * size;
    gl_Position = projectionMatrix * center;
    vPoint = uv * 2.0 - 1.0;
    vEffect = aEffect;
  }
`

const flashFragment = /* glsl */ `
  varying vec2 vPoint;
  varying vec4 vEffect;

  void main() {
    vec2 p = vPoint;
    float r2 = dot(p, p);
    float falloff = 1.0 - smoothstep(0.66, 1.0, r2);
    float core = exp(-24.0 * r2);
    float halo = exp(-5.4 * r2);
    vec2 q = vec2(p.x + p.y, p.x - p.y) * 0.707107;
    float glint = exp(-68.0 * abs(p.y) - 2.9 * abs(p.x));
    glint += exp(-42.0 * abs(q.x) - 4.7 * abs(q.y)) * 0.68;
    glint += exp(-50.0 * abs(q.y) - 4.8 * abs(q.x)) * 0.60;
    vec3 warm = mix(vec3(0.35, 1.65, 3.25), vec3(3.75, 0.90, 0.21), vEffect.z);
    vec3 light = mix(warm, vec3(4.2, 3.6, 2.9), max(core, glint * 0.72));
    gl_FragColor = vec4(light, falloff * (core * 0.72 + halo * 0.29 + glint * 0.80) * vEffect.y);
    #include <colorspace_fragment>
  }
`

const waveFragment = /* glsl */ `
  varying vec2 vPoint;
  varying vec4 vEffect;

  float band(float distance, float width) {
    return 1.0 - smoothstep(width * 0.37, width, distance);
  }

  void main() {
    float radius = length(vPoint);
    float angle = atan(vPoint.y, vPoint.x);
    float rough = 0.012 * sin(angle * 13.0 + vEffect.w * 6.28)
      + 0.007 * cos(angle * 29.0 - vEffect.x * 9.0);
    float front = band(abs(radius - 0.81 + rough), 0.033);
    float glow = band(abs(radius - 0.79 + rough), 0.115) * 0.38;
    float seam = pow(0.5 + 0.5 * sin(angle * 7.0 + vEffect.w * 6.28), 1.8);
    float echo = band(abs(radius - 0.61 - rough), 0.021) * (0.25 + 0.75 * seam);
    vec3 hot = mix(vec3(0.48, 1.68, 3.1), vec3(3.05, 0.92, 0.26), vEffect.z);
    vec3 colour = mix(hot, vec3(0.40, 1.47, 2.64), echo * 0.54);
    float alpha = (front * (0.62 + 0.30 * seam) + glow + echo * 0.56) * vEffect.y;
    gl_FragColor = vec4(colour, alpha);
    #include <colorspace_fragment>
  }
`

const plumeFragment = /* glsl */ `
  varying vec2 vPoint;
  varying vec4 vEffect;

  float noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    vec4 hashes = fract(sin(vec4(dot(i, vec2(127.1, 311.7))) + vec4(0.0, 127.1, 311.7, 438.8)) * 43758.5453);
    return mix(mix(hashes.x, hashes.y, f.x), mix(hashes.z, hashes.w, f.x), f.y);
  }

  void main() {
    float age = vEffect.x;
    vec2 p = vPoint;
    vec2 samplePoint = p * 3.4 + vec2(vEffect.w * 17.0, age * 0.76);
    float grain = noise(samplePoint) * 0.71 + noise(samplePoint * 2.35 + 5.3) * 0.29;
    float radius = length(p) + 0.38 * (grain - 0.54);
    float cloud = 1.0 - smoothstep(0.24, 0.95, radius);
    float heat = 1.0 - smoothstep(0.10, 0.59, age);
    float ember = clamp(cloud * (0.55 + grain * 0.96) - 0.25, 0.0, 1.0);
    vec3 smoke = mix(vec3(0.028, 0.026, 0.055), vec3(0.225, 0.122, 0.138), grain);
    vec3 fire = mix(vec3(1.70, 0.23, 0.045), vec3(4.25, 2.36, 0.92), ember * ember);
    vec3 colour = mix(smoke, fire, heat * (0.25 + ember * 0.75));
    float alpha = cloud * (0.59 + grain * 0.40) * vEffect.y;
    gl_FragColor = vec4(colour, alpha);
    #include <colorspace_fragment>
  }
`

function makeBillboards(group: Group, name: string, count: number, fragment: string, blending: Blending, order: number) {
  const geometry = new PlaneGeometry(2, 2)
  const attributes = new InstancedBufferAttribute(new Float32Array(count * 4), 4).setUsage(DynamicDrawUsage)
  geometry.setAttribute('aEffect', attributes)
  const material = new ShaderMaterial({
    vertexShader: billboardVertex,
    fragmentShader: fragment,
    blending,
    transparent: true,
    depthWrite: false,
    toneMapped: false,
  })
  const mesh = new InstancedMesh(geometry, material, count)
  mesh.name = name
  mesh.renderOrder = order
  mesh.frustumCulled = false
  mesh.instanceMatrix.setUsage(DynamicDrawUsage)
  mesh.count = 0
  group.add(mesh)
  return { mesh, attributes }
}

type Billboards = ReturnType<typeof makeBillboards>

function burst() {
  return { position: new Vector3(), age: 0, life: 0, scale: 1, destroyed: false, seed: 0 }
}

function particle() {
  return { position: new Vector3(), velocity: new Vector3(), age: 0, life: 0, size: 1, seed: 0 }
}

export function createExplosionEffects() {
  const group = new Group()
  group.name = 'Effetti impatto Vega'
  const glow = makeBillboards(group, 'VegaEsplosioniBagliori', burstSlots, flashFragment, AdditiveBlending, 17)
  const wave = makeBillboards(group, 'VegaEsplosioniOnda', burstSlots, waveFragment, AdditiveBlending, 18)
  const gas = makeBillboards(group, 'VegaEsplosioniGas', plumeSlots, plumeFragment, NormalBlending, 16)
  const debris = new InstancedMesh(new OctahedronGeometry(1), new MeshBasicMaterial({
    transparent: true, blending: AdditiveBlending, depthWrite: false, toneMapped: false, opacity: 0.92,
  }), debrisSlots)
  debris.name = 'VegaEsplosioniFrammenti'
  debris.frustumCulled = false
  debris.renderOrder = 19
  debris.count = 0
  debris.instanceMatrix.setUsage(DynamicDrawUsage)
  debris.setColorAt(0, firstHeat)
  debris.instanceColor?.setUsage(DynamicDrawUsage)
  group.add(debris)

  return {
    group, glow, wave, gas, debris,
    bursts: Array.from({ length: burstSlots }, burst),
    plumes: Array.from({ length: plumeSlots }, particle),
    shards: Array.from({ length: debrisSlots }, () => ({ ...particle(), rotation: new Quaternion() })),
    burstIndex: 0, plumeIndex: 0, shardIndex: 0,
    rng: 705541,
    transform: new Object3D(),
    color: new Color(),
  }
}

export type ExplosionEffects = ReturnType<typeof createExplosionEffects>

function random(effects: ExplosionEffects) {
  effects.rng = (Math.imul(effects.rng, 1664525) + 1013904223) >>> 0
  return effects.rng / 4294967296
}

function randomDirection(effects: ExplosionEffects, direction: Vector3) {
  const height = 2 * random(effects) - 1
  const angle = 2 * Math.PI * random(effects)
  const rim = Math.sqrt(1 - height * height)
  direction.set(Math.cos(angle) * rim, height, Math.sin(angle) * rim)
}

export function emitExplosion(effects: ExplosionEffects, position: Vector3, scale: number, destroyed: boolean) {
  const size = MathUtils.clamp(scale, 0.55, 2.3)
  const event = effects.bursts[effects.burstIndex]
  effects.burstIndex = (effects.burstIndex + 1) % burstSlots
  event.position.copy(position)
  event.age = 0
  event.life = destroyed ? 0.86 : 0.36
  event.scale = size
  event.destroyed = destroyed
  event.seed = random(effects)

  const plumeCount = destroyed ? 8 : 2
  for (let index = 0; index < plumeCount; index += 1) {
    const plume = effects.plumes[effects.plumeIndex]
    effects.plumeIndex = (effects.plumeIndex + 1) % plumeSlots
    randomDirection(effects, plume.velocity)
    plume.position.copy(position).addScaledVector(plume.velocity, index === 0 ? 0 : (0.21 + random(effects) * 0.58) * size)
    plume.velocity.multiplyScalar((destroyed ? 1.25 + 2.2 * random(effects) : 0.62 + 1.4 * random(effects)) * size)
    plume.age = index === 0 ? 0 : -random(effects) * (destroyed ? 0.13 : 0.065)
    plume.life = destroyed ? 1.10 + 0.52 * random(effects) : 0.24 + 0.20 * random(effects)
    plume.size = (destroyed ? 0.95 + 0.94 * random(effects) : 0.27 + 0.34 * random(effects)) * size
    plume.seed = random(effects)
  }

  const fragmentCount = destroyed ? 58 : 14
  for (let index = 0; index < fragmentCount; index += 1) {
    const shard = effects.shards[effects.shardIndex]
    effects.shardIndex = (effects.shardIndex + 1) % debrisSlots
    randomDirection(effects, shard.velocity)
    const hotChunk = destroyed && index < 11
    shard.rotation.setFromUnitVectors(up, shard.velocity)
    shard.position.copy(position).addScaledVector(shard.velocity, (0.04 + random(effects) * 0.55) * size)
    shard.velocity.multiplyScalar(size * (destroyed ? 2.8 + random(effects) * 10 : 1.6 + random(effects) * 5.8))
    shard.age = 0
    shard.life = destroyed ? 0.43 + random(effects) * 0.92 : 0.15 + random(effects) * 0.25
    shard.size = size * (hotChunk ? 0.067 + random(effects) * 0.086 : 0.023 + random(effects) * 0.054)
    shard.seed = random(effects)
  }
}

function billboard(batch: Billboards, transform: Object3D, index: number, position: Vector3,
  radius: number, age: number, alpha: number, strength: number, seed: number) {
  transform.position.copy(position)
  transform.scale.setScalar(radius)
  transform.updateMatrix()
  batch.mesh.setMatrixAt(index, transform.matrix)
  batch.attributes.setXYZW(index, age, alpha, strength, seed)
}

function drawCount(batch: Billboards, count: number) {
  batch.mesh.count = count
  if (count === 0) return
  batch.mesh.instanceMatrix.needsUpdate = true
  batch.attributes.needsUpdate = true
}

export function updateExplosions(effects: ExplosionEffects, dt: number) {
  const { glow, wave, gas, debris, transform, color } = effects
  transform.quaternion.identity()
  let flashes = 0
  let waves = 0
  for (const event of effects.bursts) {
    if (event.age >= event.life) continue
    event.age += dt
    if (event.age >= event.life) continue

    const age = event.age / event.life
    const strength = Number(event.destroyed)
    const flash = Math.exp(-event.age * (event.destroyed ? 10 : 15))
    if (flash > 0.034) {
      const radius = (event.destroyed ? 3.15 + age * 4.8 : 1.38 + age * 1.2) * event.scale
      billboard(glow, transform, flashes++, event.position, radius, age, flash, strength, event.seed)
    }
    const spread = 1 - (1 - age) ** 2
    const waveRadius = event.scale * (event.destroyed ? 1.5 + 7.8 * spread : 0.28 + 1.98 * spread)
    const waveAlpha = (1 - age) ** 1.6 * (event.destroyed ? 0.84 : 0.53)
    billboard(wave, transform, waves++, event.position, waveRadius, age, waveAlpha, strength, event.seed)
  }
  drawCount(glow, flashes)
  drawCount(wave, waves)

  let clouds = 0
  for (const plume of effects.plumes) {
    if (plume.age >= plume.life) continue
    plume.age += dt
    if (plume.age < 0 || plume.age >= plume.life) continue

    const age = plume.age / plume.life
    plume.position.addScaledVector(plume.velocity, dt)
    const alpha = Math.min(1, plume.age * 25) * (1 - age) ** 0.82 * 0.89
    const radius = plume.size * (0.51 + age * 1.57)
    billboard(gas, transform, clouds++, plume.position, radius, age, alpha, 0, plume.seed)
  }
  drawCount(gas, clouds)

  let fragments = 0
  const damp = Math.exp(-dt * 1.8)
  for (const shard of effects.shards) {
    if (shard.age >= shard.life) continue
    shard.age += dt
    if (shard.age >= shard.life) continue

    const heat = 1 - shard.age / shard.life
    const size = shard.size * (0.25 + 0.75 * heat)
    shard.position.addScaledVector(shard.velocity, dt)
    shard.velocity.multiplyScalar(damp)
    transform.position.copy(shard.position)
    transform.quaternion.copy(shard.rotation)
    transform.scale.set(size, size * (2.5 + shard.seed * 4.9), size)
    transform.updateMatrix()
    debris.setMatrixAt(fragments, transform.matrix)
    debris.setColorAt(fragments++, color.copy(lastHeat).lerp(firstHeat, heat ** 2.4).multiplyScalar(heat ** 0.83))
  }
  debris.count = fragments
  if (fragments > 0) {
    debris.instanceMatrix.needsUpdate = true
    if (debris.instanceColor) debris.instanceColor.needsUpdate = true
  }
}

export function disposeExplosionEffects(effects: ExplosionEffects) {
  for (const mesh of [effects.glow.mesh, effects.wave.mesh, effects.gas.mesh, effects.debris]) {
    mesh.dispose()
    mesh.geometry.dispose()
    mesh.material.dispose()
  }
}
