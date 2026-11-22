<template>
  <section class="hero" aria-labelledby="home-hero-title">
    <img
      class="hero__media"
      :src="hero.image"
      alt=""
      fetchpriority="high"
      decoding="async"
    />
    <div class="hero__scrim" aria-hidden="true"></div>

    <div class="hp-container hero__inner">
      <div class="hero__copy">
        <p class="hero__eyebrow"><span></span>{{ hero.eyebrow }}</p>
        <h1 id="home-hero-title" class="hero__title">
          <span class="hero__product">{{ hero.titleLead }}</span>
          <em>{{ hero.titleAccent }}</em>
        </h1>
        <p class="hero__lead">{{ hero.lead }}</p>

        <div class="hero__actions">
          <template v-for="action in hero.actions" :key="action.label">
            <a
              v-if="action.href"
              :href="action.href"
              :class="['hp-btn', action.primary ? 'hp-btn--primary' : 'hp-btn--ghost']"
            >
              {{ action.label }}
            </a>
            <router-link
              v-else
              :to="action.to"
              :class="['hp-btn', action.primary ? 'hp-btn--primary' : 'hp-btn--ghost']"
            >
              {{ action.label }}
              <el-icon v-if="action.primary"><ArrowRight /></el-icon>
            </router-link>
          </template>
        </div>

        <p class="hero__note">{{ hero.note }}</p>
      </div>
    </div>

    <a class="hero__scroll" href="#about" aria-label="向下了解 ITEA-Agent">
      <span>向下发现</span>
      <i aria-hidden="true"></i>
    </a>
  </section>
</template>

<script setup>
import { hero } from '../content'
</script>

<style scoped>
.hero {
  position: relative;
  display: flex;
  align-items: center;
  min-height: calc(100svh - 64px);
  overflow: hidden;
  background: #0a2033;
  color: #fff;
}

.hero__media,
.hero__scrim {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.hero__media {
  object-fit: cover;
  object-position: 62% center;
  animation: hero-breathe 18s ease-in-out infinite alternate;
}

.hero__scrim {
  background:
    linear-gradient(90deg, rgba(5, 20, 35, 0.94) 0%, rgba(5, 20, 35, 0.79) 38%, rgba(5, 20, 35, 0.27) 72%, rgba(5, 20, 35, 0.18) 100%),
    linear-gradient(0deg, rgba(5, 20, 35, 0.7) 0%, transparent 42%);
}

.hero__inner {
  position: relative;
  z-index: 1;
  padding-top: 72px;
  padding-bottom: 104px;
}

.hero__copy {
  max-width: 760px;
}

.hero__copy > * {
  animation: hero-rise 760ms var(--ease-out) both;
}

.hero__copy > *:nth-child(2) { animation-delay: 100ms; }
.hero__copy > *:nth-child(3) { animation-delay: 200ms; }
.hero__copy > *:nth-child(4) { animation-delay: 300ms; }
.hero__copy > *:nth-child(5) { animation-delay: 400ms; }

.hero__eyebrow {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: var(--fs-sm);
  font-weight: 600;
  letter-spacing: 0.18em;
  color: rgba(255, 255, 255, 0.82);
}

.hero__eyebrow span {
  width: 32px;
  height: 1px;
  background: var(--accent-600);
}

.hero__title {
  margin-top: var(--sp-5);
  line-height: 1;
}

.hero__product {
  display: block;
  font-family: var(--font-serif);
  font-size: clamp(64px, 8.4vw, 116px);
  font-weight: 600;
  letter-spacing: -0.055em;
  color: #fff;
}

.hero__title em {
  display: block;
  max-width: 720px;
  margin-top: var(--sp-5);
  font-family: var(--font-serif);
  font-size: clamp(30px, 3.8vw, 54px);
  font-style: normal;
  font-weight: 500;
  line-height: 1.24;
  letter-spacing: -0.025em;
  color: #f1d3a4;
}

.hero__lead {
  max-width: 560px;
  margin-top: var(--sp-5);
  font-size: var(--fs-lg);
  line-height: 1.8;
  color: rgba(255, 255, 255, 0.8);
}

.hero__actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-3);
  margin-top: var(--sp-7);
}

.hero__actions .hp-btn {
  min-width: 148px;
  height: 50px;
}

.hero__actions .hp-btn--primary {
  background: #e3b673;
  border-color: #e3b673;
  color: #102638;
  box-shadow: 0 12px 32px rgba(227, 182, 115, 0.22);
}

.hero__actions .hp-btn--primary:hover {
  background: #f0cb93;
  border-color: #f0cb93;
  box-shadow: 0 16px 36px rgba(227, 182, 115, 0.3);
}

.hero__actions .hp-btn--ghost {
  background: rgba(255, 255, 255, 0.06);
  border-color: rgba(255, 255, 255, 0.42);
  color: #fff;
  backdrop-filter: blur(8px);
}

.hero__actions .hp-btn--ghost:hover {
  background: rgba(255, 255, 255, 0.14);
  border-color: rgba(255, 255, 255, 0.75);
  color: #fff;
}

.hero__note {
  margin-top: var(--sp-4);
  font-size: var(--fs-sm);
  letter-spacing: 0.04em;
  color: rgba(255, 255, 255, 0.58);
}

.hero__scroll {
  position: absolute;
  right: var(--sp-10);
  bottom: var(--sp-7);
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: var(--fs-xs);
  letter-spacing: 0.16em;
  color: rgba(255, 255, 255, 0.7);
}

.hero__scroll i {
  position: relative;
  display: block;
  width: 44px;
  height: 1px;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.25);
}

.hero__scroll i::after {
  content: '';
  position: absolute;
  inset: 0;
  background: #fff;
  transform: translateX(-100%);
  animation: scroll-line 2s ease-in-out infinite;
}

@keyframes hero-rise {
  from { opacity: 0; transform: translateY(24px); }
  to { opacity: 1; transform: translateY(0); }
}

@keyframes hero-breathe {
  from { transform: scale(1.03); }
  to { transform: scale(1.09) translate3d(-0.6%, -0.6%, 0); }
}

@keyframes scroll-line {
  0% { transform: translateX(-100%); }
  55%, 100% { transform: translateX(100%); }
}

@media (max-width: 1024px) {
  .hero__copy {
    max-width: 650px;
  }

  .hero__scroll {
    right: var(--sp-7);
  }
}

@media (max-width: 767px) {
  .hero__media {
    object-position: 68% center;
  }

  .hero__scrim {
    background:
      linear-gradient(90deg, rgba(5, 20, 35, 0.91), rgba(5, 20, 35, 0.56)),
      linear-gradient(0deg, rgba(5, 20, 35, 0.8), transparent 55%);
  }

  .hero__inner {
    padding-top: 56px;
    padding-bottom: 88px;
  }

  .hero__eyebrow {
    font-size: 11px;
    letter-spacing: 0.12em;
  }

  .hero__product {
    font-size: clamp(50px, 15vw, 68px);
  }

  .hero__title em {
    margin-top: var(--sp-4);
    font-size: clamp(28px, 8vw, 38px);
  }

  .hero__lead {
    font-size: var(--fs-base);
    line-height: 1.75;
  }

  .hero__actions {
    margin-top: var(--sp-6);
  }

  .hero__scroll {
    right: var(--sp-5);
    bottom: var(--sp-5);
  }
}

@media (max-width: 420px) {
  .hero__actions {
    flex-direction: column;
  }

  .hero__actions .hp-btn {
    width: 100%;
  }

  .hero__scroll {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .hero__media,
  .hero__copy > *,
  .hero__scroll i::after {
    animation: none;
  }
}
</style>
