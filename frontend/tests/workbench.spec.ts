import { expect, test } from '@playwright/test'

async function login(page: import('@playwright/test').Page) {
  await page.goto('/')
  await page.getByPlaceholder('账号').fill(process.env.WEB_USERNAME || 'demo')
  await page.getByPlaceholder('密码').fill(process.env.WEB_PASSWORD || 'DGAgent@2026')
  await page.getByRole('button', { name: '登录' }).click()
  await expect(page.getByRole('heading', { name: '从业务问题到数据服务' })).toBeVisible()
}

test('主场景可生成、查看、导出并审核服务卡', async ({ page }) => {
  await login(page)
  await page.getByTestId('question-input').fill('我要开展农村公路项目省级补助资金使用监督，请帮我发现所需数据，并设计一个数据服务。')
  await page.getByTestId('analyze-button').click()
  await expect(page.getByTestId('service-card')).toBeVisible()
  await expect(page.getByTestId('service-card').getByText('GLCSGL.XM_ZJBF', { exact: true })).toBeVisible()
  await expect(page.getByTestId('service-card').getByText('GLNCGL.GCGL_NCYB', { exact: true })).toBeVisible()
  await expect(page.getByTestId('agent-timeline')).toContainText('执行事实校验')

  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出 Markdown' }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toMatch(/\.md$/)

  await page.getByText('证据链图谱').first().click()
  await expect(page.getByTestId('evidence-graph')).toBeVisible()

  await page.getByText('语义映射审核').first().click()
  await expect(page.getByText('批准只代表人工确认当前候选')).toBeVisible()
  await page.getByRole('button', { name: '确认' }).first().click()
  await expect(page.getByText('approved').first()).toBeVisible()
})

test('超出范围问题拒绝虚假排名', async ({ page }) => {
  await login(page)
  await page.getByTestId('question-input').fill('哪个地市今年资金使用最差？')
  await page.getByTestId('analyze-button').click()
  await expect(page.getByTestId('scenario-summary')).toContainText('拒绝生成真实排名')
  await page.getByRole('tab', { name: '使用说明' }).click()
  await expect(page.getByText(/没有真实金额/)).toBeVisible()
})

test('导入管理显示真实统计与 fixture 边界', async ({ page }) => {
  await login(page)
  await page.getByText('数据导入管理').first().click()
  await page.getByRole('button', { name: '登记当前解析结果' }).click()
  await expect(page.getByTestId('import-job')).toContainText('3275')
  await expect(page.getByTestId('import-job')).toContainText('未发现，已如实记录')
})

test('泳道图完整适配容器且不产生内部滚动', async ({ page }) => {
  await login(page)
  await page.getByText('业务泳道图检索').first().click()
  await page.locator('.example-row button', { hasText: '养护工程项目备案' }).click()
  await expect(page.locator('.swimlane-canvas')).toBeVisible()

  const dimensions = await page.locator('.swimlane-canvas-wrap').evaluate((element) => ({
    clientWidth: element.clientWidth,
    clientHeight: element.clientHeight,
    scrollWidth: element.scrollWidth,
    scrollHeight: element.scrollHeight,
    overflow: getComputedStyle(element).overflow,
  }))
  expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.clientWidth + 1)
  expect(dimensions.scrollHeight).toBeLessThanOrEqual(dimensions.clientHeight + 1)
  expect(dimensions.overflow).toBe('hidden')
})
