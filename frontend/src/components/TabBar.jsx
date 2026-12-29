import { useNavigate } from 'react-router-dom';
import { IconBell, IconLayoutDashboard, IconList, IconPlus } from '@tabler/icons-react';

const TABS = [
  { key: 'deals', label: 'Обʼєкти', path: '/', icon: IconList },
  { key: 'notifications', label: 'Сповіщення', path: '/notifications', icon: IconBell },
  { key: 'admin', label: 'Адмін', path: '/admin', icon: IconLayoutDashboard, adminOnly: true },
];

/**
 * Floating navigation (DESIGN.md § 5): a dark pill with the sections and a green "+" for a new object.
 * The active section shows its icon and name, the others only their name.
 */
export default function TabBar({ active, unreadCount = 0, isAdmin = false, canCreate = true }) {
  const navigate = useNavigate();
  const tabs = TABS.filter(tab => !tab.adminOnly || isAdmin);

  return (
    <div className="navbar">
      <nav className="navbar-pill">
        {tabs.map(({ key, label, path, icon: Icon }) => {
          const on = key === active;
          return (
            <button
              key={key}
              className={`navbar-tab${on ? ' on' : ''}`}
              onClick={on ? undefined : () => navigate(path)}
              aria-current={on ? 'page' : undefined}
            >
              {on && <Icon size={18} stroke={2.2} />}
              <span>{label}</span>
              {key === 'notifications' && unreadCount > 0 && (
                <span className="navbar-dot"><span className="sr-only">{unreadCount} непрочитаних</span></span>
              )}
            </button>
          );
        })}
      </nav>
      {canCreate && (
        <button className="navbar-fab" onClick={() => navigate('/deals/new')} aria-label="Новий обʼєкт">
          <IconPlus size={24} stroke={2.4} />
        </button>
      )}
    </div>
  );
}
