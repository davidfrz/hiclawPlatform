import { useState, useEffect } from 'react'
import { Table, Card, Grid, Statistic, Tag, Button, Space, Message } from '@arco-design/web-react'
import { IconUser, IconPlayArrow, IconPause, IconStorage, IconRefresh, IconUpload, IconDelete } from '@arco-design/web-react/icon'
import { api } from '../../api/client'

const { Row, Col } = Grid

export default function TenantsPage() {
  const [tenants, setTenants] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  const refresh = async () => {
    setLoading(true)
    try {
      const res = await api.get<any>('/admin/tenants')
      setTenants(res.tenants)
    } catch (e: any) { Message.error(e.message) }
    setLoading(false)
  }

  useEffect(() => { refresh() }, [])

  const running = tenants.filter(t => t.container_status === 'running').length
  const totalMem = tenants.reduce((s, t) => s + (t.mem_usage_mb || 0), 0)

  const handleAction = async (tenantId: number, action: 'start' | 'stop' | 'upgrade') => {
    try {
      await api.post(`/admin/tenants/${tenantId}/${action}`)
      Message.success(`${action} 成功`)
      refresh()
    } catch (e: any) { Message.error(e.message) }
  }

  const handleDelete = async (tenantId: number, username: string) => {
    if (!window.confirm(`确定彻底删除租户 "${username}"？\n\n此操作将：\n• 停止并删除容器\n• 删除所有数据\n• 删除用户账号\n\n此操作不可撤销！`)) return
    try {
      await api.delete(`/admin/tenants/${tenantId}`)
      Message.success(`租户 ${username} 已删除`)
      refresh()
    } catch (e: any) { Message.error(e.message) }
  }

  const handleUpgradeAll = async () => {
    if (!window.confirm('确定批量升级所有运行中的租户容器？')) return
    try {
      const res = await api.post<any>('/admin/tenants/upgrade-all')
      const failed = res.results.filter((r: any) => r.status === 'failed')
      if (failed.length > 0) {
        Message.warning(`${res.results.length - failed.length} 个成功，${failed.length} 个失败`)
      } else {
        Message.success(`全部 ${res.results.length} 个租户升级成功`)
      }
      refresh()
    } catch (e: any) { Message.error(e.message) }
  }

  const columns = [
    { title: '用户名', dataIndex: 'username' },
    { title: '状态', dataIndex: 'container_status', render: (s: string) => (
      <Tag color={s === 'running' ? 'green' : s === 'not_found' ? 'gray' : 'orange'}>{s}</Tag>
    )},
    { title: '内存', dataIndex: 'mem_usage_mb', render: (v: number) => v ? `${v} MB` : '-' },
    { title: 'CPU', dataIndex: 'cpu_percent', render: (v: number) => v ? `${v}%` : '-' },
    { title: '端口', render: (_: any, r: any) => `${r.port_gateway}-${r.port_element}` },
    { title: 'LLM', render: (_: any, r: any) => r.default_model || '-' },
    { title: '创建时间', dataIndex: 'created_at' },
    { title: '操作', render: (_: any, r: any) => (
      <Space>
        {r.container_status === 'running'
          ? <Button size="small" status="danger" icon={<IconPause />} onClick={() => handleAction(r.user_id, 'stop')}>停止</Button>
          : <Button size="small" type="primary" icon={<IconPlayArrow />} onClick={() => handleAction(r.user_id, 'start')}>启动</Button>
        }
        {r.container_status === 'running' && (
          <Button size="small" type="outline" icon={<IconUpload />}
            onClick={() => window.confirm('升级将重启该租户容器，确定？') && handleAction(r.user_id, 'upgrade')}>
            升级
          </Button>
        )}
        <Button size="small" status="danger" type="outline" icon={<IconDelete />}
          onClick={() => handleDelete(r.user_id, r.username)}>
          清除
        </Button>
      </Space>
    )},
  ]

  return (
    <Space direction="vertical" size="large" style={{ width: '100%' }}>
      <Row gutter={16}>
        <Col span={6}><Card><Statistic title="总租户数" value={tenants.length} prefix={<IconUser />} /></Card></Col>
        <Col span={6}><Card><Statistic title="运行中" value={running} suffix={<Tag color="green">active</Tag>} /></Card></Col>
        <Col span={6}><Card><Statistic title="已停止" value={tenants.length - running} /></Card></Col>
        <Col span={6}><Card><Statistic title="总内存占用" value={totalMem} suffix="MB" prefix={<IconStorage />} /></Card></Col>
      </Row>
      <Card title="租户列表" extra={
        <Space>
          <Button onClick={handleUpgradeAll} type="outline" icon={<IconUpload />}>批量升级</Button>
          <Button onClick={refresh} icon={<IconRefresh />}>刷新</Button>
        </Space>
      }>
        <Table columns={columns} data={tenants} rowKey="id" loading={loading} pagination={false} />
      </Card>
    </Space>
  )
}
