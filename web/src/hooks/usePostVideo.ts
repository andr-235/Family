import { useEffect, useState } from 'react'
import { getPostVideo } from '../api/posts'

export function usePostVideo(token: string, postId: string, videoId: string) {
  const [attempt, setAttempt] = useState(0)
  const [url, setUrl] = useState('')
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (!attempt) return
    const controller = new AbortController()
    let objectUrl = ''
    void getPostVideo(token, postId, videoId, controller.signal).then((blob) => {
      if (controller.signal.aborted) return
      objectUrl = URL.createObjectURL(blob)
      setUrl(objectUrl)
      setLoading(false)
    }).catch(() => {
      if (controller.signal.aborted) return
      setFailed(true)
      setLoading(false)
    })
    return () => {
      controller.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [attempt, token, postId, videoId])

  function load() {
    setFailed(false)
    setUrl('')
    setLoading(true)
    setAttempt((value) => value + 1)
  }

  return { url, loading, failed, load }
}
