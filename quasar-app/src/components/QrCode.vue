<template>
  <div class="si-qr" :style="{ width: size, height: size }" role="img" :aria-label="`QR code ${label || ''}`" v-html="svg" />
</template>

<script>
/**
 * QR code drawn as SVG in the browser (no network needed). The value is the bundle's opaque
 * token only; USB scanners type it into the scan box followed by Enter.
 */
import QRCode from 'qrcode'

export default {
  name: 'QrCode',
  props: {
    value: { type: String, required: true },
    size: { type: String, default: '120px' },
    label: { type: String, default: '' }
  },
  emits: ['ready'],
  data () {
    return { svg: '' }
  },
  watch: {
    value: { immediate: true, handler: 'render' }
  },
  methods: {
    async render () {
      if (!this.value) { this.svg = ''; return }
      // Generated locally from a random token, so the markup is ours (safe for v-html).
      this.svg = await QRCode.toString(this.value, { type: 'svg', margin: 1, errorCorrectionLevel: 'M' })
      this.$nextTick(() => this.$emit('ready'))
    }
  }
}
</script>

<style scoped>
.si-qr :deep(svg) { width: 100%; height: 100%; display: block; shape-rendering: crispEdges; }
</style>
