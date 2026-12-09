import { useQuery } from '@tanstack/react-query'
import { getStorageUsage } from '../api/storage'

export function useStorageUsage(token: string) {
  const query = useQuery({
    queryKey: ['storage-usage'],
    queryFn: ({ signal }) => getStorageUsage(token, signal),
    gcTime: 0,
    networkMode: 'always',
    retry: false,
    refetchOnWindowFocus: false,
  })

  return {
    result: query.isFetching
      ? null
      : query.isError
        ? { failed: true }
        : query.data
          ? { usage: query.data }
          : null,
    reload: () => {
      void query.refetch()
    },
  }
}
