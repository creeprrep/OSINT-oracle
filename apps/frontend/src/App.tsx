import { lazy, Suspense, useSyncExternalStore } from 'react'
import {
  ChevronRight,
  FolderOpen,
  GitFork,
  LayoutDashboard,
  Menu,
  PanelLeftClose,
  RefreshCw,
  Workflow,
} from 'lucide-react'
import { useReadiness } from './api'
import { useLayout } from './layout'
import { Button } from './ui/button'
import { CasesPage, Workspace } from './investigations/Workspace'
import { PluginsPage } from './intelligence/Intelligence'

const GraphLanding = lazy(() =>
  import('./graph/GraphExplorer').then((module) => ({
    default: module.GraphLanding,
  })),
)

function subscribe(callback: () => void) {
  window.addEventListener('hashchange', callback)
  return () => window.removeEventListener('hashchange', callback)
}

function Overview() {
  const readiness = useReadiness()
  const status = readiness.isPending
    ? 'Проверка'
    : readiness.isError
      ? 'Недоступен'
      : 'Подключён'
  return (
    <>
      <div className="eyebrow">
        <span className="accent-line" /> Локальная платформа
      </div>
      <h1>Обзор системы</h1>
      <p className="intro">
        Состояние рабочего пространства и локальных сервисов.
      </p>
      <div className="section-heading">
        <h2>Сервисы</h2>
        <span>Состояние подключения</span>
      </div>
      <section className="service-card" aria-label="Состояние API">
        <div className="service-icon">
          <Workflow size={24} />
        </div>
        <div className="service-text">
          <h3>API и база данных</h3>
          <p role="status">
            {readiness.isPending
              ? 'Проверяем подключение…'
              : readiness.isError
                ? 'Не удалось подтвердить готовность. Проверьте backend и миграции.'
                : 'API отвечает, схема базы данных актуальна.'}
          </p>
        </div>
        <span className={readiness.isSuccess ? 'badge good' : 'badge'}>
          {status}
        </span>
        <Button
          variant="outline"
          onClick={() => void readiness.refetch()}
          disabled={readiness.isFetching}
        >
          <RefreshCw size={16} /> Проверить
        </Button>
      </section>
      <div className="section-heading">
        <h2>Рабочее пространство</h2>
      </div>
      <section className="empty-card">
        <div className="empty-icon">
          <FolderOpen size={28} />
        </div>
        <h3>Расследования</h3>
        <p>Откройте дела, объекты, связи и заметки.</p>
        <Button asChild variant="outline">
          <a href="#/cases">Открыть расследования</a>
        </Button>
      </section>
    </>
  )
}

export function App() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash)
  const parts = hash.replace(/^#\/?/, '').split('/')
  const plugins = parts[0] === 'plugins'
  const graph = parts[0] === 'graph'
  const cases = parts[0] === 'cases'
  const caseId = cases ? parts[1] : undefined
  const tab =
    parts[2] === 'intelligence' ||
    parts[2] === 'ai' ||
    parts[2] === 'graph' ||
    parts[2] === 'entities' ||
    parts[2] === 'relations' ||
    parts[2] === 'notes' ||
    parts[2] === 'events'
      ? parts[2]
      : 'overview'
  const { navigationOpen, toggleNavigation, closeNavigation } = useLayout()
  return (
    <div className="shell">
      <aside className={navigationOpen ? 'sidebar sidebar-open' : 'sidebar'}>
        <div className="brand">
          <svg viewBox="0 0 40 40" aria-hidden="true" className="brand-mark">
            <path
              d="M20 3 38 35H2L20 3Z"
              fill="none"
              stroke="currentColor"
              strokeWidth="3"
            />
            <path d="m20 16 8 15H12l8-15Z" fill="currentColor" />
          </svg>
          <div>
            <strong>ORACLE</strong>
            <span>OSINT PLATFORM</span>
          </div>
          <button
            className="close-nav"
            onClick={closeNavigation}
            aria-label="Закрыть меню"
          >
            <PanelLeftClose size={20} />
          </button>
        </div>
        <nav aria-label="Основная навигация">
          <p className="nav-label">Рабочее пространство</p>
          <a
            href="#/"
            onClick={closeNavigation}
            className={
              !cases && !plugins && !graph ? 'nav-entry selected' : 'nav-entry'
            }
            aria-current={!cases && !plugins && !graph ? 'page' : undefined}
          >
            <LayoutDashboard size={19} />
            Обзор
          </a>
          <a
            href="#/graph"
            onClick={closeNavigation}
            className={graph ? 'nav-entry selected' : 'nav-entry'}
            aria-current={graph ? 'page' : undefined}
          >
            <GitFork size={19} /> Graph Explorer
          </a>
          <a
            href="#/cases"
            onClick={closeNavigation}
            className={cases ? 'nav-entry selected' : 'nav-entry'}
            aria-current={cases ? 'page' : undefined}
          >
            <FolderOpen size={19} />
            Расследования
          </a>
          <a
            href="#/plugins"
            onClick={closeNavigation}
            className={plugins ? 'nav-entry selected' : 'nav-entry'}
            aria-current={plugins ? 'page' : undefined}
          >
            Модули
          </a>
        </nav>
        <div className="sidebar-footer">
          <div>
            Локальная среда <small>ORACLE 0.2.0</small>
          </div>
        </div>
      </aside>
      {navigationOpen && (
        <button
          className="scrim"
          onClick={closeNavigation}
          aria-label="Закрыть меню"
        />
      )}
      <main className="main">
        <header className="topbar">
          <button
            className="menu-toggle"
            onClick={toggleNavigation}
            aria-label="Открыть меню"
          >
            <Menu size={21} />
          </button>
          <span>Рабочее пространство</span>
          <ChevronRight size={15} />
          <strong>
            {plugins
              ? 'Модули'
              : graph
                ? 'Graph Explorer'
                : cases
                  ? 'Расследования'
                  : 'Обзор'}
          </strong>
        </header>
        <div className="content">
          {graph ? (
            <Suspense fallback={<p role="status">Загрузка графа…</p>}>
              <GraphLanding />
            </Suspense>
          ) : plugins ? (
            <PluginsPage />
          ) : cases ? (
            caseId ? (
              <Workspace key={caseId} caseId={caseId} tab={tab} />
            ) : (
              <CasesPage />
            )
          ) : (
            <Overview />
          )}
        </div>
      </main>
    </div>
  )
}
