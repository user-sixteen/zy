<script setup>
/** 品牌标记：以书页与知识星芒构成“知屿”的视觉符号。 */
defineProps({
  size: { type: Number, default: 40 },
})
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 48 48" fill="none" aria-hidden="true">
    <defs>
      <linearGradient id="brand-surface" x1="6" y1="4" x2="42" y2="46" gradientUnits="userSpaceOnUse">
        <stop stop-color="#EFF7C8" />
        <stop offset="1" stop-color="#88D9C4" />
      </linearGradient>
    </defs>
    <rect x="2" y="2" width="44" height="44" rx="14" fill="url(#brand-surface)" />
    <path d="M12 30.5C15.9 29.1 19.9 29.3 24 31.6C28.1 29.3 32.1 29.1 36 30.5V15.8C32 14.4 28 14.8 24 17.2C20 14.8 16 14.4 12 15.8V30.5Z" fill="#12302D" stroke="#12302D" stroke-width="1.6" stroke-linejoin="round" />
    <path d="M24 17.5V31.2" stroke="#A9E4D3" stroke-width="1.5" stroke-linecap="round" />
    <path d="M30.6 8.2L31.8 11.1L34.8 12.3L31.8 13.5L30.6 16.4L29.4 13.5L26.4 12.3L29.4 11.1L30.6 8.2Z" fill="#12302D" />
  </svg>
</template>

