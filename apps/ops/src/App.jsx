import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchClaim, fetchClaims, fetchHealth } from './api.js'
import QueuePanel from './components/QueuePanel.jsx'
import DetailPanel from './components/DetailPanel.jsx'
import Dashboard from './components/Dashboard.jsx'
import OpsAssistant from './components/OpsAssistant.jsx'
import Icon from './components/Icon.jsx'
import './App.css'

const DEFAULT_FILTERS = { q: '', status: '', claim_type: '', needs_estimate: '', sort: 'created_at', order: 'desc' }

export default function App() {
  const [filters, setFilters] = useState(DEFAULT_FILTERS)
  const [claims, setClaims] = useState(null)
  const [listError, setListError] = useState(null)
  const [listLoading, setListLoading] = useState(true)

  const [selectedId, setSelectedId] = useState(null)
  const [detail, setDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState(null)

  const [mobileView, setMobileView] = useState('list')
  const [backendDown, setBackendDown] = useState(false)
  const [view, setView] = useState('dashboard') // dashboard | queue
  const requestId = useRef(0)

  const loadList = useCallback(async (currentFilters) => {
    const id = ++requestId.current
    setListLoading(true)
    try {
      const rows = await fetchClaims(currentFilters)
      if (id === requestId.current) {
        setClaims(rows)
        setListError(null)
        setBackendDown(false)
      }
    } catch (err) {
      if (id === requestId.current) {
        setListError(err)
        setBackendDown(err.status === 0)
      }
    } finally {
      if (id === requestId.current) setListLoading(false)
    }
  }, [])

  // Debounced reload on any filter change (search box stays responsive).
  useEffect(() => {
    const timer = setTimeout(() => loadList(filters), filters.q ? 250 : 0)
    return () => clearTimeout(timer)
  }, [filters, loadList])

  const loadDetail = useCallback(async (claimId) => {
    setDetailLoading(true)
    setDetailError(null)
    try {
      const fresh = await fetchClaim(claimId)
      setDetail(fresh)
      setBackendDown(false)
    } catch (err) {
      setDetailError(err)
      setBackendDown(err.status === 0)
    } finally {
      setDetailLoading(false)
    }
  }, [])

  const selectClaim = useCallback(
    (claimId) => {
      setSelectedId(claimId)
      setMobileView('detail')
      loadDetail(claimId)
    },
    [loadDetail],
  )

  // After a mutation: refresh the open claim and the queue (persisted state).
  const refreshAfterMutation = useCallback(
    async (claimId) => {
      await Promise.all([loadDetail(claimId), loadList(filters)])
    },
    [loadDetail, loadList, filters],
  )

  useEffect(() => {
    fetchHealth().catch(() => setBackendDown(true))
  }, [])

  return (
    <div className="desk">
      <OpsAssistant claim={detail} />
      <aside className="rail">
        <span className="wordmark">
          ClaimDesk <em>Ops</em>
        </span>
        <nav className="rail-nav" aria-label="Workspace">
          <button
            type="button"
            className={view === 'dashboard' ? 'is-active' : ''}
            onClick={() => setView('dashboard')}
          >
            <Icon name="bolt" size={16} /> Command centre
          </button>
          <button
            type="button"
            className={view === 'queue' ? 'is-active' : ''}
            onClick={() => setView('queue')}
          >
            <Icon name="file" size={16} /> Claims queue
          </button>
        </nav>
        <span className="rail-note">every action is audited</span>
      </aside>

      <div className="desk-main">
        {backendDown ? (
          <p className="backend-banner" role="alert">
            The ClaimDesk backend is not responding. Start it on port 8000, then retry.
          </p>
        ) : null}

        {view === 'dashboard' ? (
          <Dashboard
            onFilter={(patch) => {
              setFilters({ ...DEFAULT_FILTERS, ...patch })
              setView('queue')
            }}
            onOpenClaim={(claimId) => {
              setView('queue')
              selectClaim(claimId)
            }}
          />
        ) : (
          <div className={`desk-body${mobileView === 'detail' ? ' show-detail' : ''}`}>
            <aside className="desk-queue" aria-label="Claims queue">
              <QueuePanel
                claims={claims}
                filters={filters}
                onFilters={setFilters}
                loading={listLoading}
                error={listError}
                onRetry={() => loadList(filters)}
                selectedId={selectedId}
                onSelect={selectClaim}
              />
            </aside>

            <main className="desk-detail" aria-label="Claim review">
              <DetailPanel
                claimId={selectedId}
                detail={detail}
                loading={detailLoading}
                error={detailError}
                onRetry={() => selectedId && loadDetail(selectedId)}
                onMutated={refreshAfterMutation}
                onBack={() => setMobileView('list')}
              />
            </main>
          </div>
        )}
      </div>
    </div>
  )
}
