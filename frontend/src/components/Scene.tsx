import { useEffect, useRef } from 'react'
import { drawScene, makeFlock } from '../scene'

type Props = { stop: boolean; birds: number; autumn: boolean; seed: number }

const still = matchMedia('(prefers-reduced-motion: reduce)').matches

/** The sea at night: the turbines follow our advice, with one bird per expected bird. */
export default function Scene({ stop, birds, autumn, seed }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  // the drawing runs outside React, 60 times per second, and reads the newest values from here
  const state = useRef({ stop, autumn, flock: makeFlock(birds, seed) })
  const redraw = useRef(() => {})

  useEffect(() => {
    state.current = { stop, autumn, flock: makeFlock(birds, seed) }
    redraw.current()
  }, [stop, birds, autumn, seed])

  useEffect(() => {
    const element = canvas.current!
    const sky = new Image()
    let frame = 0
    let last = 0
    let angle = 0
    let speed = still ? 0 : 1 // 1 is turning, 0 is standing still

    const draw = (time: number) =>
      drawScene(element, sky, { ...state.current, angle, time, still })

    const tick = (time: number) => {
      const seconds = Math.min(0.05, (time - last) / 1000)
      last = time
      const wanted = state.current.stop ? 0 : 1
      speed += (wanted - speed) * Math.min(1, seconds * 1.1) // slow down or start gently
      angle += speed * seconds * 1.25
      draw(time)
      frame = requestAnimationFrame(tick)
    }

    sky.onload = () => draw(last)
    sky.src = '/sky.jpg'

    // no drawing while the scene is scrolled out of view
    const visible = new IntersectionObserver(([entry]) => {
      cancelAnimationFrame(frame)
      if (entry.isIntersecting && !still) frame = requestAnimationFrame(tick)
    })
    visible.observe(element)

    const resized = new ResizeObserver(() => draw(last))
    resized.observe(element)
    if (still) redraw.current = () => draw(0)

    return () => {
      cancelAnimationFrame(frame)
      visible.disconnect()
      resized.disconnect()
      sky.onload = null
      redraw.current = () => {}
    }
  }, [])

  return <canvas ref={canvas} aria-hidden="true" />
}
