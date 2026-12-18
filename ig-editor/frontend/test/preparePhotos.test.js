import test from 'node:test'
import assert from 'node:assert/strict'
import { preparePhotos } from '../src/utils/preparePhotos.js'

test('prepares images one at a time and releases failed images', async (t) => {
  let active = 0
  let peak = 0
  const closed = []
  const globals = ['window', 'createImageBitmap', 'document', 'crypto']
  const originals = globals.map(name => Object.getOwnPropertyDescriptor(globalThis, name))
  t.after(() => globals.forEach((name, i) => {
    if (originals[i]) Object.defineProperty(globalThis, name, originals[i])
    else delete globalThis[name]
  }))

  globalThis.window = { createImageBitmap: true }
  globalThis.createImageBitmap = async file => {
    active++
    peak = Math.max(peak, active)
    return {
      width: 1500,
      height: 2000,
      file,
      close() { active--; closed.push(file.name) },
    }
  }
  globalThis.document = {
    createElement() {
      let image
      return {
        getContext: () => ({ drawImage: img => { image = img } }),
        toBlob: callback => setTimeout(() => callback(image.file.name === 'bad.jpg' ? null : new Blob(['jpeg'])), 0),
        toDataURL: () => 'data:image/jpeg;base64,cHJldmlldw==',
      }
    },
  }
  Object.defineProperty(globalThis, 'crypto', { configurable: true, value: undefined })

  const { prepared, failed } = await preparePhotos([
    { name: 'first.jpg' },
    { name: 'bad.jpg' },
    { name: 'last.jpg' },
  ])
  assert.deepEqual(prepared.map(photo => photo.name), ['first.jpg', 'last.jpg'])
  assert.deepEqual(failed, ['bad.jpg'])
  assert.deepEqual(closed, ['first.jpg', 'bad.jpg', 'last.jpg'])
  assert.equal(peak, 1)
  assert.equal(active, 0)
})
