import { defineStore } from 'pinia'
import { api, type AgentResult, type AgentStep } from '../api/client'

export const useAgentStore = defineStore('agent', {
  state: () => ({
    runId: '',
    loading: false,
    error: '',
    result: null as AgentResult | null,
    events: [] as AgentStep[],
  }),
  actions: {
    async analyze(question: string, targetUser: string) {
      this.loading = true
      this.error = ''
      this.result = null
      this.events = []
      try {
        const created = await api.analyze(question, targetUser)
        this.runId = created.run_id
        await this.loadEvents()
        await this.loadRun()
        if (!this.result) throw new Error('Agent 运行结束但未返回结果')
      } catch (error) {
        this.error = error instanceof Error ? error.message : String(error)
        throw error
      } finally {
        this.loading = false
      }
    },
    async loadRun() {
      if (!this.runId) return
      const run = await api.getRun(this.runId)
      if (run.status === 'failed') throw new Error(run.error_message || 'Agent 分析失败')
      this.result = run.result
    },
    loadEvents() {
      return new Promise<void>((resolve) => {
        if (!this.runId) return resolve()
        const source = new EventSource(api.eventUrl(this.runId))
        source.addEventListener('agent_step', (event) => {
          this.events.push(JSON.parse((event as MessageEvent).data) as AgentStep)
        })
        source.addEventListener('done', () => {
          source.close()
          resolve()
        })
        source.onerror = () => {
          source.close()
          resolve()
        }
      })
    },
  },
})
