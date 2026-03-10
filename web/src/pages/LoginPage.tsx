import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Card, Form, Input, Button, Tabs, Message, Space, Typography } from '@arco-design/web-react'
import { IconLock, IconUser, IconEmail } from '@arco-design/web-react/icon'
import { api } from '../api/client'
import { useAuth } from '../stores/auth'
import './LoginPage.css'

const { Title, Paragraph } = Typography

export default function LoginPage() {
  const [activeTab, setActiveTab] = useState('login')
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()
  const { login } = useAuth()

  const handleLogin = async (values: { username: string; password: string }) => {
    setLoading(true)
    try {
      const res = await api.post<any>('/auth/login', values)
      login(res.token, res.username, res.is_admin)
      Message.success('登录成功')
      navigate('/dashboard')
    } catch (e: any) {
      Message.error(e.message || '登录失败')
    } finally {
      setLoading(false)
    }
  }

  const handleRegister = async (values: { username: string; password: string; email?: string }) => {
    setLoading(true)
    try {
      await api.post<any>('/auth/register', values)
      Message.success('注册成功，请登录')
      setActiveTab('login')
    } catch (e: any) {
      Message.error(e.message || '注册失败')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-page">
      <div className="login-brand">
        <div className="brand-content">
          <Title heading={1} className="brand-title">HiClaw</Title>
          <Paragraph className="brand-slogan">5 分钟部署一支 AI Agent 团队</Paragraph>
          <Space direction="vertical" size="large" className="brand-features">
            <FeatureCard icon="🔒" title="安全设计" desc="Worker 永远不持有真实 API Key，只有消费者令牌" />
            <FeatureCard icon="💬" title="IM 全程可见" desc="所有通信在 Matrix 房间中，随时介入指挥" />
            <FeatureCard icon="⚡" title="一键启动" desc="自动配置 AI 网关、Matrix 服务器、文件存储" />
          </Space>
          <div className="brand-diagram">
            <code>你 → Manager → Worker Alice (前端)<br/>
            &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;→ Worker Bob (后端)</code>
          </div>
          <div className="mobile-guide">
            <Title heading={5} className="mobile-title">📱 移动端连接</Title>
            <Paragraph className="mobile-desc">
              下载 <a href="https://element.io/download" target="_blank" rel="noreferrer">Element</a> 或 <a href="https://fluffychat.im/" target="_blank" rel="noreferrer">FluffyChat</a>，在手机上管理你的 Agent 团队。
            </Paragraph>
            <div className="mobile-steps">
              <div className="mobile-step">
                <span className="step-num">1</span>
                <span>安装 Element（iOS / Android / Desktop）</span>
              </div>
              <div className="mobile-step">
                <span className="step-num">2</span>
                <span>登录本平台后，在控制台获取你的 Matrix 服务器地址</span>
              </div>
              <div className="mobile-step">
                <span className="step-num">3</span>
                <span>Element 中选择「其他服务器」，填入地址并登录</span>
              </div>
            </div>
            <Paragraph className="mobile-tip">
              登录后即可在手机上与 Manager 和 Worker 实时对话，支持群组聊天和通知推送。
            </Paragraph>
          </div>
        </div>
      </div>
      <div className="login-form-area">
        <Card className="login-card">
          <Tabs activeTab={activeTab} onChange={setActiveTab}>
            <Tabs.TabPane key="login" title="登录">
              <Form onSubmit={handleLogin} autoComplete="off" size="large">
                <Form.Item field="username" rules={[{ required: true, message: '请输入用户名' }]}>
                  <Input prefix={<IconUser />} placeholder="用户名" />
                </Form.Item>
                <Form.Item field="password" rules={[{ required: true, message: '请输入密码' }]}>
                  <Input.Password prefix={<IconLock />} placeholder="密码" />
                </Form.Item>
                <Button type="primary" htmlType="submit" long loading={loading}>登录</Button>
              </Form>
            </Tabs.TabPane>
            <Tabs.TabPane key="register" title="注册">
              <Form onSubmit={handleRegister} autoComplete="off" size="large">
                <Form.Item field="username" rules={[{ required: true, minLength: 3, message: '用户名至少 3 个字符' }]}>
                  <Input prefix={<IconUser />} placeholder="用户名" />
                </Form.Item>
                <Form.Item field="password" rules={[{ required: true, minLength: 8, message: '密码至少 8 个字符' }]}>
                  <Input.Password prefix={<IconLock />} placeholder="密码" />
                </Form.Item>
                <Form.Item field="email">
                  <Input prefix={<IconEmail />} placeholder="邮箱（可选）" />
                </Form.Item>
                <Button type="primary" htmlType="submit" long loading={loading}>注册</Button>
              </Form>
            </Tabs.TabPane>
          </Tabs>
        </Card>
      </div>
    </div>
  )
}

function FeatureCard({ icon, title, desc }: { icon: string; title: string; desc: string }) {
  return (
    <div className="feature-card">
      <span className="feature-icon">{icon}</span>
      <div>
        <strong>{title}</strong>
        <Paragraph className="feature-desc">{desc}</Paragraph>
      </div>
    </div>
  )
}
