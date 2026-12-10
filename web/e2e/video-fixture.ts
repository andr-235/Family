// Synthetic 16×16 VP8 clip (blue then green), one second, no audio.
export const videoBytes = Buffer.from(
  'GkXfo59ChoEBQveBAULygQRC84EIQoKEd2VibUKHgQJChYECGFOAZ0DNFUmpZrAq17GDD0JARImIQI9AAAAAAABNgIxGYW1pbHkgdGVzdHNXQYxGYW1pbHkgdGVzdHMWVK5ro66h14EBc8WBAYOBASPjg4QdzWUAhoVWX1ZQOOCGsIEQuoEQH0O2devngQCjsoEAAICQAQCdASoQABAAAUAmJaACdLoAA5gA/vtV4/+lwf/S4P/pcH/pcH8bss4bpAAAo7KBAfSA0AEAnQEqEAAQAAFAJiWgAnS6AfgAA7AA/vNpl/5sCBmh9MH/ppHjSPGkfKaAAA==',
  'base64',
)
export const videoFile = (index: number) => ({
  name: `video-${index}.webm`,
  mimeType: 'video/webm',
  buffer: videoBytes,
})
