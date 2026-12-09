export type PostDraft = { text: string; files: File[]; eventDate?: string; video?: File }

const storeName = 'new-posts'
const memory = new Map<string, { draft: PostDraft | null }>()
let database: Promise<IDBDatabase> | undefined

function openDatabase() {
  database ??= new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open('family-drafts', 1)
    request.onupgradeneeded = () => request.result.createObjectStore(storeName)
    request.onsuccess = () => {
      const db = request.result
      db.onversionchange = () => {
        db.close()
        database = undefined
      }
      resolve(db)
    }
    request.onerror = () => reject(request.error)
  }).catch((error: unknown) => {
    database = undefined
    throw error
  })
  return database
}

export async function readPostDraft(accountId: string) {
  try {
    const db = await openDatabase()
    const draft = await new Promise<PostDraft | undefined>((resolve, reject) => {
      const request = db.transaction(storeName).objectStore(storeName).get(accountId)
      request.onsuccess = () => resolve(request.result as PostDraft | undefined)
      request.onerror = () => reject(request.error)
    })
    const pending = memory.get(accountId)
    return { draft: pending ? pending.draft : draft, available: !pending }
  } catch {
    return { draft: memory.get(accountId)?.draft, available: false }
  }
}

export async function savePostDraft(accountId: string, draft: PostDraft | null) {
  const pending = { draft }
  memory.set(accountId, pending)
  try {
    const db = await openDatabase()
    await new Promise<void>((resolve, reject) => {
      const transaction = db.transaction(storeName, 'readwrite')
      transaction.oncomplete = () => resolve()
      transaction.onabort = () => reject(transaction.error)
      const store = transaction.objectStore(storeName)
      if (draft) store.put(draft, accountId)
      else store.delete(accountId)
    })
    if (memory.get(accountId) === pending) memory.delete(accountId)
    return true
  } catch {
    return false
  }
}
