import React, { useEffect, useState } from 'react';
import { Lightbulb, RefreshCw, MessageSquareText, CheckCircle, Trash2, Undo2 } from 'lucide-react';

import { get, put, del } from '../lib/request';
import { notify } from '../services/feedback';
import { NoticeBanner, PageHeader, PageLoading, SectionHeader } from './ui';

interface SuggestionRecord {
  id: number;
  item_title: string;
  user_message: string;
  suggestion_summary: string;
  category: string;
  status: string;
  created_at: string;
}

interface SuggestionStats {
  total: number;
  by_category: { category: string; count: number }[];
  by_item: { item_title: string; count: number }[];
  recent: SuggestionRecord[];
}

const CATEGORY_LABELS: Record<string, string> = {
  feature: '功能建议',
  experience: '体验优化',
  price: '价格相关',
  logistics: '物流发货',
  other: '其他',
};

const STATUS_LABELS: Record<string, { text: string; color: string }> = {
  pending: { text: '待处理', color: 'bg-yellow-100 text-yellow-800' },
  completed: { text: '已完成', color: 'bg-green-100 text-green-800' },
  deleted: { text: '已删除', color: 'bg-gray-100 text-gray-500' },
};

/**
 * 买家建议统计。
 *
 * AI 识别到买家提出产品建议后会自动记录（见 app/suggestion_analyzer.py），
 * 这里按商品和功能分类聚合展示，方便卖家定期查看改进点。
 * 支持标记完成、删除操作。
 */
const SuggestionStats: React.FC = () => {
  const [stats, setStats] = useState<SuggestionStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [showDeleted, setShowDeleted] = useState(false);

  const load = () => {
    setLoading(true);
    get<SuggestionStats>('/buyer-suggestions/stats')
      .then(setStats)
      .catch(() => notify('加载建议统计失败', 'error'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const handleStatusChange = (id: number, newStatus: string) => {
    put(`/buyer-suggestions/${id}/status`, { status: newStatus })
      .then(() => {
        notify(newStatus === 'completed' ? '已标记为完成' : '状态已更新', 'success');
        load();
      })
      .catch(() => notify('操作失败', 'error'));
  };

  const handleDelete = (id: number) => {
    if (!confirm('确定要删除这条建议吗？')) return;
    del(`/buyer-suggestions/${id}`)
      .then(() => {
        notify('已删除', 'success');
        load();
      })
      .catch(() => notify('删除失败', 'error'));
  };

  if (loading && !stats) return <PageLoading />;

  const topCategory = stats?.by_category[0];
  const filteredRecent = showDeleted
    ? stats?.recent || []
    : stats?.recent.filter(r => r.status !== 'deleted') || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="买家建议统计"
        description="AI 自动识别买家的产品建议并记录，按商品与功能分类聚合"
        icon={Lightbulb}
        actions={
          <button onClick={load} disabled={loading} className="rounded-lg border px-3 py-1.5 text-sm hover:bg-[var(--surface-hover)]">
            <RefreshCw className={`mr-1 inline h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            刷新
          </button>
        }
      />

      {stats && stats.total === 0 && (
        <NoticeBanner type="info">
          还没有记录到买家建议。当买家提出产品改进建议时，AI 会虚心感谢并自动记录到这里。
        </NoticeBanner>
      )}

      {stats && stats.total > 0 && (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
            <div className="rounded-xl border p-4">
              <p className="text-xs text-[var(--text-soft)]">建议总数</p>
              <p className="mt-1 text-2xl font-bold">{stats.total}</p>
            </div>
            {topCategory && (
              <div className="rounded-xl border p-4">
                <p className="text-xs text-[var(--text-soft)]">最集中的分类</p>
                <p className="mt-1 text-2xl font-bold">
                  {CATEGORY_LABELS[topCategory.category] || topCategory.category}
                  <span className="ml-2 text-sm font-normal text-[var(--text-soft)]">{topCategory.count} 条</span>
                </p>
              </div>
            )}
            <div className="rounded-xl border p-4">
              <p className="text-xs text-[var(--text-soft)]">涉及商品</p>
              <p className="mt-1 text-2xl font-bold">{stats.by_item.length} 个</p>
            </div>
          </div>

          <SectionHeader title="按功能分类" icon={Lightbulb} />
          <div className="overflow-x-auto rounded-xl border">
            <table className="w-full text-sm">
              <thead className="bg-[var(--surface-hover)] text-left text-xs text-[var(--text-soft)]">
                <tr>
                  <th className="px-4 py-2">功能分类</th>
                  <th className="px-4 py-2">建议数</th>
                  <th className="px-4 py-2">占比</th>
                </tr>
              </thead>
              <tbody>
                {stats.by_category.map((c) => (
                  <tr key={c.category} className="border-t">
                    <td className="px-4 py-2 font-medium">{CATEGORY_LABELS[c.category] || c.category}</td>
                    <td className="px-4 py-2">{c.count}</td>
                    <td className="px-4 py-2 text-[var(--text-soft)]">
                      {stats.total > 0 ? Math.round((c.count / stats.total) * 100) : 0}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <SectionHeader title="按商品分类" icon={MessageSquareText} />
          <div className="overflow-x-auto rounded-xl border">
            <table className="w-full text-sm">
              <thead className="bg-[var(--surface-hover)] text-left text-xs text-[var(--text-soft)]">
                <tr>
                  <th className="px-4 py-2">商品</th>
                  <th className="px-4 py-2">建议数</th>
                </tr>
              </thead>
              <tbody>
                {stats.by_item.map((it) => (
                  <tr key={it.item_title} className="border-t">
                    <td className="px-4 py-2">{it.item_title}</td>
                    <td className="px-4 py-2">{it.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between">
            <SectionHeader title="最近建议明细" icon={MessageSquareText} />
            <label className="flex items-center gap-2 text-sm text-[var(--text-soft)]">
              <input
                type="checkbox"
                checked={showDeleted}
                onChange={(e) => setShowDeleted(e.target.checked)}
                className="rounded"
              />
              显示已删除
            </label>
          </div>
          <div className="space-y-2">
            {filteredRecent.map((r) => {
              const statusInfo = STATUS_LABELS[r.status] || STATUS_LABELS.pending;
              return (
                <div key={r.id} className={`rounded-xl border p-3 text-sm ${r.status === 'deleted' ? 'opacity-50' : ''}`}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-medium">{r.item_title || '未知商品'}</span>
                    <div className="flex items-center gap-2">
                      <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs ${statusInfo.color}`}>
                        {statusInfo.text}
                      </span>
                      <span className="shrink-0 rounded-full bg-[var(--surface-hover)] px-2 py-0.5 text-xs">
                        {CATEGORY_LABELS[r.category] || r.category}
                      </span>
                    </div>
                  </div>
                  <p className="mt-1 text-[var(--text-soft)]">买家：{r.user_message}</p>
                  <p className="mt-0.5">摘要：{r.suggestion_summary}</p>
                  <div className="mt-2 flex items-center justify-between">
                    <p className="text-xs text-[var(--text-soft)]">{r.created_at}</p>
                    <div className="flex gap-2">
                      {r.status !== 'completed' && r.status !== 'deleted' && (
                        <button
                          onClick={() => handleStatusChange(r.id, 'completed')}
                          className="rounded-lg border border-green-300 px-2 py-1 text-xs text-green-700 hover:bg-green-50"
                        >
                          <CheckCircle className="mr-1 inline h-3 w-3" />
                          标记完成
                        </button>
                      )}
                      {r.status === 'completed' && (
                        <button
                          onClick={() => handleStatusChange(r.id, 'pending')}
                          className="rounded-lg border border-yellow-300 px-2 py-1 text-xs text-yellow-700 hover:bg-yellow-50"
                        >
                          <Undo2 className="mr-1 inline h-3 w-3" />
                          恢复待处理
                        </button>
                      )}
                      {r.status !== 'deleted' && (
                        <button
                          onClick={() => handleDelete(r.id)}
                          className="rounded-lg border border-red-300 px-2 py-1 text-xs text-red-700 hover:bg-red-50"
                        >
                          <Trash2 className="mr-1 inline h-3 w-3" />
                          删除
                        </button>
                      )}
                      {r.status === 'deleted' && (
                        <button
                          onClick={() => handleStatusChange(r.id, 'pending')}
                          className="rounded-lg border px-2 py-1 text-xs hover:bg-[var(--surface-hover)]"
                        >
                          <Undo2 className="mr-1 inline h-3 w-3" />
                          恢复
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
};

export default SuggestionStats;