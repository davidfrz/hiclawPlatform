import { useState, useEffect } from 'react'
import { Card, Grid, Tag, Button, Space, Form, Select, Input, Descriptions, Message, Spin, Link } from '@arco-design/web-react'
import { IconPlayArrow, IconPause, IconRefresh, IconLink, IconDelete } from '@arco-design/web-react/icon'
import { api } from '../api/client'

const { Row, Col } = Grid

interface TenantStatus {
  status?: string
  container_status?: string
  admin_user?: string
  admin_password?: string
  port_gateway?: number
  port_console?: number
  port_element?: number
  tenant_id?: string
  llm_provider?: string
  default_model?: string
  feishu_app_id?: string
}

export default function DashboardPage() {
  const [status, setStatus] = useState<TenantStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [actionLoading, setActionLoading] = useState(false)

  const refresh = async () => {
    setLoading(true)
    try {
      const res = await api.get<TenantStatus>('/tenants/status')
      setStatus(res)
    } catch { /* ignore */ }
    setLoading(false)
  }

  useEffect(() => { refresh() }, [])

  const doAction = async (action: string, confirm?: string) => {
    if (confirm && !window.confirm(confirm)) return
    setActionLoading(true)
    try {
      await api.post(`/tenants/${action}`)
      Message.success(`${action} 成功`)
      if (action === 'start') {
        Message.info('容器启动中，约需 60 秒...')
        setTimeout(refresh, 5000)
      }
      await refresh()
    } catch (e: any) {
      Message.error(e.message)
    }
    setActionLoading(false)
  }

  if (loading) return <Spin style={{ display: 'block', margin: '100px auto' }} />

  const isProvisioned = status?.status !== 'not_provisioned'
  const isRunning = status?.container_status === 'running'
  const host = window.location.hostname

  return (
    <Space direction="vertical" size="large" style={{ width: '100%' }}>
      <Card title="Agent 团队状态">
        <Space>
          <Tag color={isRunning ? 'green' : isProvisioned ? 'orange' : 'gray'} size="large">
            {isRunning ? '运行中' : isProvisioned ? '已停止' : '未开通'}
          </Tag>
          {status?.llm_provider && <Tag>{status.llm_provider} / {status.default_model}</Tag>}
        </Space>
      </Card>

      {isProvisioned && (
        <>
          <Card title="LLM 配置 (BYOK)">
            <LLMForm current={status} onSaved={refresh} />
          </Card>

          <Card title="飞书集成" extra={status?.feishu_app_id ? <Tag color="green">已配置</Tag> : <Tag color="gray">未配置</Tag>}>
            <FeishuForm current={status} onSaved={refresh} />
          </Card>

          <Card title="操作">
            <Space>
              {!isRunning && <Button type="primary" icon={<IconPlayArrow />} loading={actionLoading} onClick={() => doAction('start')}>启动</Button>}
              {isRunning && <Button status="danger" icon={<IconPause />} loading={actionLoading} onClick={() => doAction('stop', '确定停止容器？')}>停止</Button>}
              <Button icon={<IconRefresh />} loading={actionLoading} onClick={() => doAction('reprovision', '重新开通将重置所有凭证，确定？')}>重新开通</Button>
            </Space>
          </Card>

          {isRunning && (
            <>
              <Card title="连接信息">
                <Descriptions column={1} data={[
                  { label: 'Element Web', value: (
                    <Link href={`http://${host}:${status?.port_element}`} target="_blank" icon={<IconLink />}>
                      打开 Element Web
                    </Link>
                  )},
                  { label: 'Matrix 服务器', value: <code>{`http://${host}:${(status?.port_element || 0) + 1}`}</code> },
                  { label: '用户名', value: <code>{status?.admin_user}</code> },
                  { label: '密码', value: <code>{status?.admin_password}</code> },
                ]} />
              </Card>
              <Card title="📱 移动端连接">
                <MobileGuide host={host} matrixPort={(status?.port_element || 0) + 1} user={status?.admin_user || ''} />
              </Card>
            </>
          )}
        </>
      )}

      {!isProvisioned && (
        <Card>
          <Button type="primary" size="large" loading={actionLoading} onClick={() => doAction('provision')}>
            开通 Agent 团队
          </Button>
        </Card>
      )}
    </Space>
  )
}

function MobileGuide({ host, matrixPort, user }: { host: string; matrixPort: number; user: string }) {
  const serverUrl = `http://${host}:${matrixPort}`

  return (
    <Space direction="vertical" size="medium" style={{ width: '100%' }}>
      <Descriptions column={1} data={[
        { label: '服务器地址', value: <code>{serverUrl}</code> },
        { label: '用户名', value: <code>{user}</code> },
      ]} />
      <div style={{ padding: '16px', background: 'var(--color-fill-1)', borderRadius: '8px', fontSize: '14px', lineHeight: '1.8' }}>
        <strong>连接步骤：</strong><br/>
        1. 下载 <a href="https://element.io/download" target="_blank" rel="noreferrer">Element</a> 或 <a href="https://fluffychat.im/" target="_blank" rel="noreferrer">FluffyChat</a>（iOS / Android / Desktop）<br/>
        2. 打开 App，点击「登录」→「编辑」或「其他服务器」<br/>
        3. 填入上方服务器地址：<code>{serverUrl}</code><br/>
        4. 使用你的用户名和密码登录<br/>
        5. 登录后即可与 Manager 和 Worker 实时对话
      </div>
    </Space>
  )
}

function FeishuForm({ current, onSaved }: { current: TenantStatus | null; onSaved: () => void }) {
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (values: any) => {
    setLoading(true)
    try {
      await api.post('/tenants/feishu', values)
      Message.success('飞书配置已保存，重启容器后生效')
      onSaved()
    } catch (e: any) {
      Message.error(e.message)
    }
    setLoading(false)
  }

  const handleRemove = async () => {
    if (!window.confirm('确定移除飞书集成？')) return
    setLoading(true)
    try {
      await api.delete('/tenants/feishu')
      Message.success('飞书集成已移除')
      form.resetFields()
      onSaved()
    } catch (e: any) {
      Message.error(e.message)
    }
    setLoading(false)
  }

  return (
    <Space direction="vertical" size="medium" style={{ width: '100%' }}>
      <div style={{ padding: '12px 16px', background: 'var(--color-fill-1)', borderRadius: '8px', fontSize: '13px', lineHeight: '1.8' }}>
        <strong>配置步骤：</strong><br/>
        1. 登录<a href="https://open.feishu.cn/app" target="_blank" rel="noreferrer"> 飞书开放平台</a>，创建企业自建应用<br/>
        2. 开启「机器人」能力，获取 App ID 和 App Secret<br/>
        3. 填入下方表单并保存，然后重启容器<br/>
        4. 在飞书中搜索并添加你的机器人，即可与 Manager 对话
      </div>
      <Form form={form} onSubmit={handleSubmit}>
        <Row gutter={16}>
          <Col span={8}>
            <Form.Item field="feishu_app_id" label="App ID" rules={[{ required: true, message: '请输入 App ID' }]}>
              <Input placeholder="cli_xxxxxxxxxx" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item field="feishu_app_secret" label="App Secret" rules={[{ required: true, message: '请输入 App Secret' }]}>
              <Input.Password placeholder="App Secret" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item label=" ">
              <Space>
                <Button type="primary" htmlType="submit" loading={loading}>保存</Button>
                {current?.feishu_app_id && (
                  <Button status="danger" icon={<IconDelete />} loading={loading} onClick={handleRemove}>移除</Button>
                )}
              </Space>
            </Form.Item>
          </Col>
        </Row>
      </Form>
    </Space>
  )
}

function LLMForm({ current, onSaved }: { current: TenantStatus | null; onSaved: () => void }) {
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (values: any) => {
    setLoading(true)
    try {
      await api.post('/tenants/llm', values)
      Message.success('LLM 配置已保存')
      onSaved()
    } catch (e: any) {
      Message.error(e.message)
    }
    setLoading(false)
  }

  return (
    <Form form={form} onSubmit={handleSubmit} initialValues={{
      llm_provider: current?.llm_provider || 'qwen',
      default_model: current?.default_model || '',
    }}>
      <Row gutter={16}>
        <Col span={6}>
          <Form.Item field="llm_provider" label="提供商">
            <Select options={[
              { label: 'Qwen (通义)', value: 'qwen' },
              { label: 'OpenAI 兼容', value: 'openai-compat' },
            ]} />
          </Form.Item>
        </Col>
        <Col span={6}>
          <Form.Item field="llm_api_key" label="API Key" rules={[{ required: true }]}>
            <Input.Password placeholder="sk-..." />
          </Form.Item>
        </Col>
        <Col span={4}>
          <Form.Item field="llm_base_url" label="Base URL">
            <Input placeholder="可选" />
          </Form.Item>
        </Col>
        <Col span={4}>
          <Form.Item field="default_model" label="模型">
            <Input placeholder="qwen3.5-plus" />
          </Form.Item>
        </Col>
        <Col span={4}>
          <Form.Item label=" ">
            <Button type="primary" htmlType="submit" loading={loading}>保存</Button>
          </Form.Item>
        </Col>
      </Row>
    </Form>
  )
}
