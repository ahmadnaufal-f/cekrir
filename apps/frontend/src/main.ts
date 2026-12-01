import { createApp } from 'vue'
import { createWebHashHistory } from 'vue-router'
import App from './App.vue'
import './style.css'
import { createShipmentServices } from './features/api'
import { registerAndroidBackButton } from './lib/android-back'
import { createAppRouter } from './router'

void createShipmentServices().then(async (services) => {
  const router = createAppRouter(services, createWebHashHistory())
  const app = createApp(App, { services }).use(router)
  await router.isReady()
  app.mount('#app')
  void registerAndroidBackButton(router).catch((error: unknown) => {
    console.error('Could not register Android Back handler', error)
  })
})
