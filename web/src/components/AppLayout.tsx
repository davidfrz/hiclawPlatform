import { Layout, Menu, Avatar, Dropdown, Button } from '@arco-design/web-react'
import { IconDashboard, IconSettings, IconPoweroff, IconApps } from '@arco-design/web-react/icon'
import { Outlet, useNavigate, useLocation } from 'react-router-dom'
import { useAuth } from '../stores/auth'

const { Header, Sider, Content } = Layout

export default function AppLayout() {
  const { username, isAdmin, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const menuItems = [
    { key: '/dashboard', icon: <IconDashboard />, label: '工作台' },
    ...(isAdmin ? [
      { key: '/admin/tenants', icon: <IconApps />, label: '租户管理' },
      { key: '/admin/monitor', icon: <IconSettings />, label: '系统监控' },
    ] : []),
  ]

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider width={200} style={{ background: '#1e293b' }}>
        <div style={{ padding: '20px', textAlign: 'center', color: '#60a5fa', fontSize: 24, fontWeight: 700 }}>
          HiClaw
        </div>
        <Menu
          selectedKeys={[location.pathname]}
          onClickMenuItem={(key) => navigate(key)}
          style={{ background: 'transparent' }}
        >
          {menuItems.map(item => (
            <Menu.Item key={item.key}>
              {item.icon} {item.label}
            </Menu.Item>
          ))}
        </Menu>
      </Sider>
      <Layout>
        <Header style={{ background: '#1e293b', padding: '0 24px', display: 'flex', alignItems: 'center', justifyContent: 'flex-end' }}>
          <Dropdown droplist={
            <Menu onClickMenuItem={(key) => { if (key === 'logout') { logout(); navigate('/login') } }}>
              <Menu.Item key="logout"><IconPoweroff /> 退出登录</Menu.Item>
            </Menu>
          }>
            <Button type="text" style={{ color: '#e2e8f0' }}>
              <Avatar size={28} style={{ marginRight: 8, background: '#60a5fa' }}>
                {username?.[0]?.toUpperCase()}
              </Avatar>
              {username}
            </Button>
          </Dropdown>
        </Header>
        <Content style={{ padding: 24, background: '#0f172a' }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  )
}
