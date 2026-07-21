import { createApp } from 'vue'
import { createPinia } from 'pinia'
import {
  ElAlert,
  ElAside,
  ElButton,
  ElCheckboxButton,
  ElCheckboxGroup,
  ElCollapse,
  ElCollapseItem,
  ElContainer,
  ElDescriptions,
  ElDescriptionsItem,
  ElEmpty,
  ElIcon,
  ElInput,
  ElMain,
  ElMenu,
  ElMenuItem,
  ElOption,
  ElSelect,
  ElStep,
  ElSteps,
  ElTable,
  ElTableColumn,
  ElTabPane,
  ElTabs,
  ElTag,
  ElUpload,
} from 'element-plus'
import 'element-plus/dist/index.css'
import App from './App.vue'
import router from './router'
import './styles.css'

const app = createApp(App).use(createPinia()).use(router)
for (const component of [
  ElAlert, ElAside, ElButton, ElCheckboxButton, ElCheckboxGroup, ElCollapse, ElCollapseItem,
  ElContainer, ElDescriptions, ElDescriptionsItem, ElEmpty, ElIcon, ElInput, ElMain, ElMenu,
  ElMenuItem, ElOption, ElSelect, ElStep, ElSteps, ElTable, ElTableColumn, ElTabPane, ElTabs,
  ElTag, ElUpload,
]) app.component(component.name!, component)
app.mount('#app')
