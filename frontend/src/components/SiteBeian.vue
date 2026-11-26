<template>
  <footer class="site-beian" aria-label="网站备案信息">
    <div class="site-beian__inner">
      <span class="site-beian__icp">黔ICP备2025046386号-3</span>
      <span class="site-beian__divider" aria-hidden="true"></span>
      <a
        class="site-beian__police"
        href="https://beian.mps.gov.cn/#/query/webSearch?code=52012102005248"
        target="_blank"
        rel="noreferrer"
      >
        <img :src="policeIcon" alt="" width="16" height="16" />
        <span>贵公网安备52012102005248号</span>
      </a>
    </div>
  </footer>
</template>

<script setup>
import policeIcon from '../assets/beian/备案图标.png'
</script>

<style scoped>
.site-beian {
  width: 100%;
  padding: 10px var(--sp-5) calc(10px + env(safe-area-inset-bottom, 0px));
  border-top: 1px solid var(--border);
  background: var(--bg-subtle);
  color: var(--text-placeholder);
  font-size: 11px;
  line-height: 1.6;
  letter-spacing: 0.02em;
}

.site-beian__inner {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 6px var(--sp-4);
  text-align: center;
}

.site-beian__icp {
  white-space: nowrap;
}

.site-beian__divider {
  width: 1px;
  height: 12px;
  background: var(--border-strong);
}

.site-beian__police {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--text-secondary);
  white-space: nowrap;
  transition: color var(--dur-fast) var(--ease);
}

.site-beian__police:hover {
  color: var(--color-primary);
}

.site-beian__police:focus-visible {
  outline: 2px solid var(--color-primary);
  outline-offset: 3px;
  border-radius: 2px;
}

.site-beian__police img {
  width: 16px;
  height: 16px;
  flex: 0 0 16px;
  object-fit: contain;
}

@media (max-width: 480px) {
  .site-beian__inner {
    flex-direction: column;
    gap: 4px;
  }

  .site-beian__divider {
    display: none;
  }
}
</style>
