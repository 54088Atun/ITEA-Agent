<template>
  <section id="about" class="intro" aria-label="网站介绍">
    <div class="hp-container">
      <div class="intro__head">
        <div>
          <p class="hp-eyebrow">{{ intro.eyebrow }}</p>
          <h2 class="intro__title">
            {{ intro.title }}<br />
            <em>{{ intro.accent }}</em>
          </h2>
        </div>
        <p class="intro__desc">{{ intro.desc }}</p>
      </div>

      <ul class="intro__grid">
        <li v-for="item in facts" :key="item.label" class="intro__item">
          <strong>{{ item.value }}</strong>
          <p class="intro__label">{{ item.label }}</p>
          <p class="intro__hint">{{ item.hint }}</p>
        </li>
      </ul>
    </div>
  </section>
</template>

<script setup>
import { facts, intro } from '../content'
</script>

<style scoped>
.intro {
  padding: 112px 0 96px;
  background: var(--bg-page);
}

.intro__head {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) minmax(260px, 0.5fr);
  gap: var(--sp-9);
  align-items: end;
}

.intro__title {
  margin-top: var(--sp-5);
  font-family: var(--font-serif);
  font-size: clamp(34px, 4vw, 54px);
  font-weight: 600;
  line-height: 1.3;
  letter-spacing: -0.025em;
  color: var(--text-primary);
}

.intro__title em {
  font-style: normal;
  color: var(--accent-600);
}

.intro__desc {
  padding-bottom: 6px;
  font-size: var(--fs-md);
  line-height: 1.9;
  color: var(--text-secondary);
}

.intro__grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--sp-7);
  margin-top: 72px;
  list-style: none;
}

.intro__item {
  padding-top: var(--sp-5);
  border-top: 1px solid var(--border-strong);
}

.intro__item strong {
  font-family: var(--font-serif);
  font-size: var(--fs-2xl);
  font-weight: 600;
  color: var(--text-primary);
}

.intro__label {
  margin-top: var(--sp-3);
  font-size: var(--fs-base);
  font-weight: 600;
  color: var(--color-primary-active);
}

.intro__hint {
  margin-top: var(--sp-2);
  font-size: var(--fs-sm);
  line-height: 1.8;
  color: var(--text-secondary);
}

@media (max-width: 960px) {
  .intro {
    padding: 80px 0 64px;
  }

  .intro__head {
    grid-template-columns: 1fr;
    gap: var(--sp-5);
  }

  .intro__desc {
    max-width: 620px;
  }

  .intro__grid {
    margin-top: 48px;
  }
}

@media (max-width: 767px) {
  .intro__title {
    font-size: 32px;
  }

  .intro__grid {
    grid-template-columns: 1fr;
    gap: var(--sp-6);
    margin-top: 40px;
  }
}
</style>
