<template>
  <div
    class="tw-shrink-0 tw-rounded-full tw-flex tw-items-center tw-justify-center tw-font-semibold tw-text-white tw-shadow-bevel"
    :style="{ width: size + 'px', height: size + 'px', fontSize: Math.round(size * 0.38) + 'px', background: gradient }"
  >
    {{ initials }}
  </div>
</template>

<script>
const PALETTE = [
  ['#3b65f5', '#1d35d7'], ['#7c3aed', '#5b21b6'], ['#0ea5e9', '#0369a1'],
  ['#12b76a', '#027a48'], ['#f79009', '#b54708'], ['#ee46bc', '#c11574']
]

export default {
  name: 'UserAvatar',
  props: {
    name: { type: String, default: '' },
    size: { type: Number, default: 36 }
  },
  computed: {
    initials () {
      return this.name.split(/[\s@.]+/).filter(Boolean).slice(0, 2).map(p => p[0].toUpperCase()).join('') || '?'
    },
    gradient () {
      const hash = [...this.name].reduce((acc, ch) => (acc * 31 + ch.charCodeAt(0)) >>> 0, 7)
      const [a, b] = PALETTE[hash % PALETTE.length]
      return `linear-gradient(145deg, ${a}, ${b})`
    }
  }
}
</script>
