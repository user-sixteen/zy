<script setup>
/** 应用根组件：承载路由视图与全局轻提示。 */
import { RouterView } from 'vue-router'
import ToastHost from './components/ToastHost.vue'
</script>

<template>
  <RouterView />
  <ToastHost />
</template>

