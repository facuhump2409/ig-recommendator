const UPLOAD_SIDE = 1024
const PREVIEW_SIDE = 600

async function decodeImage(file) {
  if (window.createImageBitmap) {
    try {
      return await createImageBitmap(file, { imageOrientation: 'from-image' })
    } catch { /* fall back to <img> */ }
  }
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const img = new Image()
    img.onload = () => { URL.revokeObjectURL(url); resolve(img) }
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('decode')) }
    img.src = url
  })
}

function drawScaled(img, maxSide) {
  const scale = Math.min(maxSide / img.width, maxSide / img.height, 1)
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(img.width * scale)
  canvas.height = Math.round(img.height * scale)
  canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height)
  return canvas
}

async function preparePhoto(file) {
  const img = await decodeImage(file)
  try {
    const upload = await new Promise(resolve => drawScaled(img, UPLOAD_SIDE).toBlob(resolve, 'image/jpeg', 0.88))
    if (!upload) throw new Error('encode')
    const preview = drawScaled(img, PREVIEW_SIDE).toDataURL('image/jpeg', 0.82)
    return { id: globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`, name: file.name, upload, preview }
  } finally {
    img.close?.()
  }
}

export async function preparePhotos(files) {
  const prepared = []
  const failed = []
  for (const file of files) {
    try {
      prepared.push(await preparePhoto(file))
    } catch {
      failed.push(file.name)
    }
  }
  return { prepared, failed }
}
