import { openDB, type DBSchema, type IDBPDatabase } from 'idb'

export type PostDraft = { text: string; files: File[]; eventDate?: string; video?: File }

const storeName = 'new-posts'

interface DraftDatabase extends DBSchema {
  [storeName]: { key: string; value: PostDraft }
}

const memory = new Map<string, { draft: PostDraft | null }>()
let database: Promise<IDBPDatabase<DraftDatabase>> | undefined

function openDatabase() {
  database ??= openDB<DraftDatabase>('family-drafts', 1, {
    upgrade(db) {
      db.createObjectStore(storeName)
    },
    blocking() {
      const connection = database
      database = undefined
      void connection?.then((db) => db.close())
    },
    terminated() {
      database = undefined
    },
  }).catch((error: unknown) => {
    database = undefined
    throw error
  })
  return database
}

export async function readPostDraft(accountId: string) {
  try {
    const db = await openDatabase()
    const draft = await db.get(storeName, accountId)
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
    const transaction = db.transaction(storeName, 'readwrite')
    await Promise.all([
      transaction.done,
      draft ? transaction.store.put(draft, accountId) : transaction.store.delete(accountId),
    ])
    if (memory.get(accountId) === pending) memory.delete(accountId)
    return true
  } catch {
    return false
  }
}
