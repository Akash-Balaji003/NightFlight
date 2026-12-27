// Draws the night sea on a canvas: photo of the sky, turbines and birds.

type Bird = { x: number; y: number; size: number; phase: number; speed: number }
type Context = CanvasRenderingContext2D
type State = {
  stop: boolean
  autumn: boolean
  flock: Bird[]
  angle: number // how far the blades have turned
  time: number // in milliseconds
  still: boolean // the visitor prefers no motion
}

const SKY = { width: 1920, height: 1080, horizon: 0.7, moonX: 0.7, moonY: 0.235 }

// random numbers that are the same every time for the same night
function randomFrom(seed: number) {
  return () => {
    seed = (Math.imul(seed ^ (seed >>> 15), 2246822519) + 0x9e3779b9) | 0
    return ((seed ^ (seed >>> 13)) >>> 0) / 4294967296
  }
}

export function makeFlock(birds: number, seed: number): Bird[] {
  const random = randomFrom(seed * 977 + 13)
  return Array.from({ length: birds }, () => {
    const direction = random() * 6.28
    const distance = Math.sqrt(random())
    return {
      x: 0.62 + Math.cos(direction) * distance * 0.36,
      y: 0.27 + Math.sin(direction) * distance * 0.19,
      size: 0.55 + random() * 0.75,
      phase: random() * 6.28,
      speed: 0.8 + random() * 0.4,
    }
  })
}

function fillShape(c: Context, points: [number, number][], fill: string | CanvasGradient) {
  c.fillStyle = fill
  c.beginPath()
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)))
  c.closePath()
  c.fill()
}

/** Match the canvas to its size on the screen, sharp on retina screens. */
function prepare(canvas: HTMLCanvasElement) {
  const c = canvas.getContext('2d')!
  const width = canvas.clientWidth
  const height = canvas.clientHeight
  const density = Math.min(devicePixelRatio || 1, 2)
  if (canvas.width !== Math.round(width * density) || canvas.height !== Math.round(height * density)) {
    canvas.width = Math.round(width * density)
    canvas.height = Math.round(height * density)
  }
  c.setTransform(density, 0, 0, density, 0, 0)
  return { c, width, height }
}

export function drawScene(canvas: HTMLCanvasElement, sky: HTMLImageElement, state: State) {
  const { c, width: w, height: h } = prepare(canvas)
  if (!w || !h) return
  const phone = w < 760

  // the photo covers the whole scene, on phones the moon moves next to the text
  const scale = Math.max(w / SKY.width, h / SKY.height)
  const skyW = SKY.width * scale
  const skyH = SKY.height * scale
  const left = phone ? w * 0.88 - skyW * SKY.moonX : (w - skyW) / 2
  const top = phone ? h * 0.325 - skyH * SKY.moonY : (h - skyH) * 0.42
  const horizon = top + skyH * SKY.horizon
  const moon = { x: left + skyW * SKY.moonX, y: top + skyH * SKY.moonY }

  c.fillStyle = '#2a3a46'
  c.fillRect(0, 0, w, h)
  if (sky.complete && sky.naturalWidth) {
    if (top > 0) {
      // fill the gap above the photo with its mirror image
      c.save()
      c.translate(0, top)
      c.scale(1, -1)
      c.drawImage(sky, left, -1, skyW, skyH)
      c.restore()
    }
    c.drawImage(sky, left, top, skyW, skyH)
  }

  // the sea gets darker towards the numbers at the bottom
  const shade = c.createLinearGradient(0, h * 0.7, 0, h)
  shade.addColorStop(0, 'rgba(16,28,37,0)')
  shade.addColorStop(1, 'rgba(16,28,37,1)')
  c.fillStyle = shade
  c.fillRect(0, h * 0.7, w, h * 0.3)

  const turbine = (x: number, size: number, below: number, pace: number) =>
    drawTurbine(c, { x: w * x, base: horizon + below, size, pace, moonX: moon.x, sceneHeight: h }, state)

  const far = phone
    ? [[0.1, 0.1, 2, 1.3], [0.3, 0.12, 3, 1.2], [0.93, 0.13, 3, 1.25]]
    : [[0.05, 0.1, 2, 1.35], [0.17, 0.11, 2, 1.25], [0.3, 0.125, 3, 1.3], [0.43, 0.15, 4, 1.2],
       [0.93, 0.15, 4, 1.2], [0.985, 0.11, 2, 1.3]]
  far.forEach(([x, size, below, pace]) => turbine(x, size * h, below, pace))
  const near = phone ? 0.6 : 1
  turbine(phone ? 0.2 : 0.56, h * 0.31 * near, h * 0.018, 1)
  turbine(phone ? 0.72 : 0.86, h * 0.47 * near, h * 0.05, 0.9)

  const heading = state.autumn ? -1 : 1 // birds fly south-west in autumn, north-east in spring
  for (const bird of state.flock) {
    const flown = (((bird.x + (heading * state.time * bird.speed) / 50000) % 1) + 1) % 1
    const bob = Math.sin(state.time / 1100 + bird.phase) * 0.004
    const x = (phone ? flown * 1.1 - 0.05 : 0.5 + flown * 0.54) * w
    const y = ((phone ? bird.y * 0.5 + 0.5 : bird.y * 1.05 + 0.02) + bob) * h
    const size = (phone ? 0.7 : 1) * bird.size ** 2 * 0.95
    const nearMoon = Math.hypot(x - moon.x, y - moon.y) < h * 0.33
    c.save()
    c.translate(x, y)
    c.scale(heading * size, size)
    drawBird(c, {
      wing: Math.sin((state.time / 95) * bird.speed + bird.phase),
      colour: nearMoon ? '#0f1a22' : '#b4c0c5', // dark against the moonlight
      opacity: phone ? 1 : Math.min(1, flown * 9), // fade out before the text
    })
    c.restore()
  }
}

type Turbine = {
  x: number
  base: number
  size: number
  pace: number
  moonX: number
  sceneHeight: number
}

function drawTurbine(c: Context, { x, base, size, pace, moonX, sceneHeight }: Turbine, state: State) {
  const top = base - size
  const half = size * 0.017 // half the width of the tower
  const blade = size * 0.68
  const lightRight = x < moonX // the side of the moon is lit
  const opacity = 1 - Math.max(0, 0.55 - size / sceneHeight) // far away is fainter

  const tower = c.createLinearGradient(x - half, 0, x + half, 0)
  tower.addColorStop(lightRight ? 0 : 1, `rgba(38,51,60,${opacity})`)
  tower.addColorStop(lightRight ? 1 : 0, `rgba(196,207,211,${opacity})`)

  // reflection in the water
  const reflection = c.createLinearGradient(0, base, 0, base + size * 0.5)
  reflection.addColorStop(0, 'rgba(12,21,28,.55)')
  reflection.addColorStop(1, 'rgba(12,21,28,0)')
  c.fillStyle = reflection
  for (let i = 0; i < 14; i++) {
    const wave = Math.sin(i * 1.9 + state.time / 700) * half * 0.8
    c.fillRect(x - half * 1.3 + wave, base + i * size * 0.034, half * 2.6, size * 0.022)
  }

  // tower, yellow foot and platform
  fillShape(c, [[x - half, base], [x - half * 0.55, top], [x + half * 0.55, top], [x + half, base]], tower)
  const foot = base - size * 0.13
  fillShape(c, [[x - half * 1.2, base + 1], [x - half * 1.15, foot], [x + half * 1.15, foot], [x + half * 1.2, base + 1]], '#5d5733')
  const from = x + (lightRight ? 0 : -half * 1.15)
  const to = x + (lightRight ? half * 1.15 : 0)
  fillShape(c, [[from, base + 1], [from, foot], [to, foot], [x + (lightRight ? half * 1.2 : 0), base + 1]], '#a3924c')
  c.fillStyle = '#2b3942'
  c.fillRect(x - half * 1.9, base - size * 0.138, half * 3.8, size * 0.008)

  // the house behind the blades
  c.fillStyle = `rgba(120,134,141,${opacity})`
  c.fillRect(x - half * 1.2, top - half * 0.9, half * 3.4, half * 1.7)

  for (let i = 0; i < 3; i++) {
    const angle = state.angle * pace * 0.75 + i * 2.0944 + pace * 2
    const light = 0.5 + 0.5 * Math.cos(angle - (lightRight ? 0.9 : -0.9))
    const grey = Math.round(70 + light * 125)
    c.save()
    c.translate(x, top)
    c.rotate(angle)
    c.fillStyle = `rgba(${grey - 6},${grey + 4},${grey + 9},${opacity})`
    c.beginPath()
    c.moveTo(-blade * 0.012, 0)
    c.quadraticCurveTo(-blade * 0.046, -blade * 0.2, -blade * 0.008, -blade * 0.985)
    c.quadraticCurveTo(0, -blade * 1.004, blade * 0.007, -blade * 0.985)
    c.quadraticCurveTo(blade * 0.012, -blade * 0.4, blade * 0.014, 0)
    c.fill()
    c.restore()
  }

  // hub and the red warning light
  c.fillStyle = `rgba(150,163,169,${opacity})`
  c.beginPath()
  c.arc(x, top, half * 1.05, 0, 7)
  c.fill()
  c.fillStyle = state.still || state.time % 2400 < 1300 ? '#ff4b38' : '#6a2620'
  c.beginPath()
  c.arc(x + half * 1.4, top - half * 1.5, Math.max(1.3, half * 0.42), 0, 7)
  c.fill()
}

function drawBird(c: Context, { wing, colour, opacity }: { wing: number; colour: string; opacity: number }) {
  c.fillStyle = colour
  c.globalAlpha = opacity
  c.beginPath() // body
  c.moveTo(13, 0)
  c.quadraticCurveTo(6, -3.4, -6, -1.2)
  c.lineTo(-13, -1.6)
  c.lineTo(-12, 1.6)
  c.quadraticCurveTo(0, 4, 13, 0)
  c.fill()
  c.beginPath() // near wing
  c.moveTo(5, -1)
  c.quadraticCurveTo(3, -9 * wing, -4, -19 * wing)
  c.quadraticCurveTo(-6, -8 * wing, -5, 0)
  c.fill()
  c.globalAlpha = 0.75 * opacity
  c.beginPath() // far wing
  c.moveTo(5, -1)
  c.quadraticCurveTo(7, -8 * wing, 3, -16 * wing - 1)
  c.quadraticCurveTo(-1, -7 * wing, -3, 0)
  c.fill()
}
