import { useState, useEffect, useRef } from 'react'
import { Card, Grid, Statistic, Progress, Table, Tag, Space, Radio } from '@arco-design/web-react'
import ReactECharts from 'echarts-for-react'
import { api } from '../../api/client'

const { Row, Col } = Grid

export default function MonitorPage() {
  const [system, setSystem] = useState<any>({})
  const [containers, setContainers] = useState<any[]>([])
  const [history, setHistory] = useState<any[]>([])
  const [timeRange, setTimeRange] = useState(1) // hours
  const wsRef = useRef<WebSocket | null>(null)

  // 获取初始数据
  useEffect(() => {
    api.get<any>('/admin/system').then(setSystem)
    api.get<any>('/admin/containers').then(r => setContainers(r.containers))
    api.get<any>(`/admin/metrics/history?hours=${timeRange}`).then(r => setHistory(r.data))
  }, [timeRange])

  // WebSocket 实时更新
  useEffect(() => {
    const token = localStorage.getItem('hiclaw_token')
    const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
    const ws = new WebSocket(`${protocol}://${window.location.host}/ws/monitor?token=${token}`)
    ws.onmessage = (e) => {
      const data = JSON.parse(e.data)
      setSystem((prev: any) => ({ ...prev, ...data }))
      setHistory((prev) => [...prev.slice(-360), data]) // 保留最近 1 小时（每 10s）
    }
    wsRef.current = ws
    return () => ws.close()
  }, [])

  const chartOption = {
    tooltip: { trigger: 'axis' },
    legend: { data: ['CPU %', '内存 %'], textStyle: { color: '#94a3b8' } },
    xAxis: {
      type: 'category',
      data: history.map(h => new Date(h.timestamp * 1000).toLocaleTimeString()),
      axisLabel: { color: '#94a3b8' },
    },
    yAxis: { type: 'value', max: 100, axisLabel: { color: '#94a3b8' } },
    series: [
      { name: 'CPU %', type: 'line', smooth: true, data: history.map(h => h.cpu_percent), lineStyle: { color: '#60a5fa' }, itemStyle: { color: '#60a5fa' } },
      { name: '内存 %', type: 'line', smooth: true, data: history.map(h => h.mem_used_gb && h.mem_total_gb ? +(h.mem_used_gb / h.mem_total_gb * 100).toFixed(1) : 0), lineStyle: { color: '#f472b6' }, itemStyle: { color: '#f472b6' } },
    ],
    backgroundColor: 'transparent',
    grid: { left: 50, right: 20, top: 40, bottom: 30 },
  }

  const containerColumns = [
    { title: '名称', dataIndex: 'name' },
    { title: '状态', dataIndex: 'status', render: (s: string) => <Tag color={s === 'running' ? 'green' : 'gray'}>{s}</Tag> },
    { title: '内存', dataIndex: 'mem_usage_mb', render: (v: number) => v ? `${v} MB` : '-' },
    { title: '镜像', dataIndex: 'image', render: (v: string) => v?.split('/').pop() || v },
  ]

  return (
    <Space direction="vertical" size="large" style={{ width: '100%' }}>
      <Row gutter={16}>
        <Col span={6}>
          <Card>
            <Statistic title="CPU 使用率" value={system.cpu_percent || 0} suffix="%" />
            <Progress percent={system.cpu_percent || 0} color="#60a5fa" style={{ marginTop: 8 }} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="内存" value={system.mem_used_gb || 0} suffix={`/ ${system.mem_total_gb || 0} GB`} />
            <Progress percent={system.mem_percent || 0} color="#f472b6" style={{ marginTop: 8 }} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="磁盘" value={system.disk_used_gb || 0} suffix={`/ ${system.disk_total_gb || 0} GB`} />
            <Progress percent={system.disk_percent || 0} color="#34d399" style={{ marginTop: 8 }} />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic title="CPU 核心数" value={system.cpu_count || 0} />
            <Statistic title="运行容器" value={containers.filter(c => c.status === 'running').length} style={{ marginTop: 8 }} />
          </Card>
        </Col>
      </Row>

      <Card title="资源趋势" extra={
        <Radio.Group value={timeRange} onChange={setTimeRange} type="button" size="small">
          <Radio value={1}>1 小时</Radio>
          <Radio value={6}>6 小时</Radio>
          <Radio value={24}>24 小时</Radio>
        </Radio.Group>
      }>
        <ReactECharts option={chartOption} style={{ height: 300 }} />
      </Card>

      <Card title="容器列表">
        <Table columns={containerColumns} data={containers} rowKey="name" pagination={false} />
      </Card>
    </Space>
  )
}
