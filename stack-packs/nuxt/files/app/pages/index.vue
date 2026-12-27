<script setup lang="ts">
const count = ref(0)
</script>

<template>
  <main>
    <h1>Get started</h1>
    <p>Edit <code>app/pages/index.vue</code> and save to see the change.</p>
    <button type="button" @click="count += 1" v-text="`Count is ${count}`" />
  </main>
</template>
