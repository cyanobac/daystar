import { describe, expect, it } from 'vitest'
import { lanesForKind, computeLaneGrids } from './zoomLayout'

describe('lanesForKind', () => {
  it('gives sleep all three lanes, meditation two, workouts one', () => {
    expect(lanesForKind('sleep')).toEqual(['hypno', 'hr', 'hrv'])
    expect(lanesForKind('meditation')).toEqual(['hr', 'hrv'])
    expect(lanesForKind('run')).toEqual(['hr'])
    expect(lanesForKind('walk')).toEqual(['hr'])
  })
})

describe('computeLaneGrids', () => {
  it('fills the height with one lane', () => {
    // avail = 531 - 28 - 38 = 465
    expect(computeLaneGrids(1, 531)).toEqual([{ top: 28, height: 465 }])
  })

  it('stacks three equal lanes with 40px gaps inside the same height', () => {
    // avail = 531 - 28 - 38 - 80 = 385 -> height 128
    const grids = computeLaneGrids(3, 531)
    expect(grids).toEqual([
      { top: 28, height: 128 },
      { top: 196, height: 128 },
      { top: 364, height: 128 },
    ])
    // last lane bottom + gutter stays within the total height
    expect(grids[2].top + grids[2].height + 38).toBeLessThanOrEqual(531)
  })

  it('stacks two equal lanes', () => {
    // avail = 531 - 28 - 38 - 40 = 425 -> height 212
    expect(computeLaneGrids(2, 531)).toEqual([
      { top: 28, height: 212 },
      { top: 280, height: 212 },
    ])
  })
})
