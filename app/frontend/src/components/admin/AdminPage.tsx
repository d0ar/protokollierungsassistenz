import { useCallback, useEffect, useState } from 'react';
import { ApiError, listAccounts, listAdminGroups, type AdminAccount, type AdminGroup } from '../../api';
import { useAuth } from '../../lib/auth';
import AccountsTab from './AccountsTab';
import AuditTab from './AuditTab';
import GroupsTab from './GroupsTab';

export type AdminTab = 'konten' | 'gruppen' | 'protokoll';

const TABS: [AdminTab, string][] = [
  ['konten', 'Konten'],
  ['gruppen', 'Gruppen'],
  ['protokoll', 'Änderungsprotokoll'],
];

interface Props {
  tab: AdminTab;
  onTab: (tab: AdminTab) => void;
}

/** Verwaltung for administrators (ADR-0010, requirement 31 block 4). */
export default function AdminPage({ tab, onTab }: Props) {
  const me = useAuth().status?.account;
  const [accounts, setAccounts] = useState<AdminAccount[] | null>(null);
  const [groups, setGroups] = useState<AdminGroup[] | null>(null);
  const [retention, setRetention] = useState({ standard: 7, max: 7 });
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(() => {
    Promise.all([listAccounts(), listAdminGroups()])
      .then(([a, g]) => {
        setAccounts(a.accounts);
        setGroups(g.groups);
        setRetention({ standard: g.retention_default, max: g.retention_max });
        setError(null);
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Fehler'));
  }, []);
  useEffect(reload, [reload]);

  if (me?.role !== 'admin') {
    return <p className="text-sm text-gray-600">Die Verwaltung steht nur Administratoren zur Verfügung.</p>;
  }

  return (
    <div className="max-w-6xl mx-auto bg-white rounded-lg border border-gray-200">
      <div className="px-6 pt-4 border-b border-gray-200">
        <h2 className="text-lg font-medium text-gray-900 mb-3">Verwaltung</h2>
        <div role="tablist" aria-label="Verwaltung" className="flex gap-1">
          {TABS.map(([key, label]) => (
            <button
              key={key}
              role="tab"
              aria-selected={tab === key}
              onClick={() => onTab(key)}
              className={`px-3 py-2 text-sm border-b-2 -mb-px ${
                tab === key ? 'border-primary-600 text-primary-700 font-medium' : 'border-transparent text-gray-600 hover:text-gray-900'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <div className="p-6">
        {error && <p className="text-sm text-red-700 mb-3">{error}</p>}
        {!accounts || !groups ? (
          <p className="text-sm text-gray-500">Wird geladen …</p>
        ) : tab === 'konten' ? (
          <AccountsTab accounts={accounts} groups={groups} me={me.username} reload={reload} />
        ) : tab === 'gruppen' ? (
          <GroupsTab groups={groups} accounts={accounts} retentionDefault={retention.standard} retentionMax={retention.max} reload={reload} />
        ) : (
          <AuditTab accounts={accounts} groups={groups} />
        )}
      </div>
    </div>
  );
}
