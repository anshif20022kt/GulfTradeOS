import { useEffect, useState } from "react";
import { clearToken, listCompanies, listPartners, login, readToken, saveToken } from "./api.js";

export default function App() {
  const [token, setToken] = useState(readToken);
  const [email, setEmail] = useState("admin@gulftradeos.local");
  const [password, setPassword] = useState("");
  const [companies, setCompanies] = useState([]);
  const [syncWarning, setSyncWarning] = useState("");
  const [selected, setSelected] = useState(null);
  const [partners, setPartners] = useState([]);
  const [loadingCompanies, setLoadingCompanies] = useState(false);
  const [loadingPartners, setLoadingPartners] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    setLoadingCompanies(true);
    setError("");
    listCompanies()
      .then((body) => {
        if (cancelled) return;
        setCompanies(Array.isArray(body.companies) ? body.companies : []);
        setSyncWarning(body.sync_warning || "");
      })
      .catch((err) => {
        if (cancelled) return;
        setCompanies([]);
        setError(err.message);
        if (/session|token|bearer|incorrect/i.test(err.message)) {
          clearToken();
          setToken("");
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingCompanies(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  async function onLogin(event) {
    event.preventDefault();
    setError("");
    try {
      const body = await login(email, password);
      saveToken(body.token);
      setToken(body.token);
      setPassword("");
    } catch (err) {
      setError(err.message);
    }
  }

  async function onSelect(company) {
    setSelected(company);
    setPartners([]);
    setLoadingPartners(true);
    setError("");
    try {
      const body = await listPartners(company.id);
      setPartners(Array.isArray(body.records) ? body.records : []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingPartners(false);
    }
  }

  function onSignOut() {
    clearToken();
    setToken("");
    setCompanies([]);
    setPartners([]);
    setSelected(null);
    setSyncWarning("");
    setError("");
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-6xl flex-col px-5 py-8">
      <header className="mb-8 flex flex-wrap items-end justify-between gap-4 border-b border-[#e2d6c4] pb-5">
        <div>
          <p className="text-sm tracking-[0.18em] text-[#0e6b67] uppercase">GulfTradeOS</p>
          <h1 className="mt-1 text-3xl font-semibold text-[#1c2430]">Companies and contacts</h1>
          <p className="mt-2 max-w-2xl text-[#5c564c]">
            Companies come from the signed-in user. Contacts are read from Odoo for the company you select.
            A contact with no company is shared and is marked Shared.
          </p>
        </div>
        {token ? (
          <button
            type="button"
            onClick={onSignOut}
            className="rounded-full border border-[#cfc3b0] bg-white px-4 py-2 text-sm"
          >
            Sign out
          </button>
        ) : null}
      </header>

      {!token ? (
        <form onSubmit={onLogin} className="max-w-md rounded-2xl border border-[#e2d6c4] bg-[#fffdf8] p-5 shadow-sm">
          <h2 className="text-lg font-semibold">Sign in</h2>
          <p className="mt-1 text-sm text-[#5c564c]">
            The company list requires a session. Use the local owner account from your environment file.
          </p>
          <label className="mt-4 block text-sm">
            Email
            <input
              className="mt-1 w-full rounded-lg border border-[#d9cdb9] bg-white px-3 py-2"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              autoComplete="username"
              required
            />
          </label>
          <label className="mt-3 block text-sm">
            Password
            <input
              className="mt-1 w-full rounded-lg border border-[#d9cdb9] bg-white px-3 py-2"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              required
            />
          </label>
          <button type="submit" className="mt-4 rounded-full bg-[#0e6b67] px-4 py-2 text-white">
            Sign in
          </button>
        </form>
      ) : (
        <section className="grid gap-5 md:grid-cols-[minmax(0,18rem)_1fr]">
          <div className="rounded-2xl border border-[#e2d6c4] bg-[#fffdf8] p-4">
            <h2 className="text-lg font-semibold">Companies</h2>
            {loadingCompanies ? <p className="mt-3 text-sm text-[#5c564c]">Loading companies…</p> : null}
            {!loadingCompanies && companies.length === 0 ? (
              <p className="mt-3 text-sm text-[#5c564c]">No companies are assigned to this user.</p>
            ) : null}
            <ul className="mt-3 space-y-2">
              {companies.map((company) => {
                const active = selected?.id === company.id;
                return (
                  <li key={company.id}>
                    <button
                      type="button"
                      onClick={() => onSelect(company)}
                      className={`w-full rounded-xl border px-3 py-3 text-left ${
                        active ? "border-[#0e6b67] bg-[#e7f3f2]" : "border-[#e2d6c4] bg-white"
                      }`}
                    >
                      <span className="block font-medium">{company.name}</span>
                      <span className="mt-1 block text-sm text-[#5c564c]">
                        {[company.country, company.currency].filter(Boolean).join(" · ") || "No country or currency"}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>

          <div className="rounded-2xl border border-[#e2d6c4] bg-[#fffdf8] p-4">
            <h2 className="text-lg font-semibold">
              {selected ? `Contacts for ${selected.name}` : "Contacts"}
            </h2>
            {!selected ? <p className="mt-3 text-sm text-[#5c564c]">Select a company to load its contacts.</p> : null}
            {loadingPartners ? <p className="mt-3 text-sm text-[#5c564c]">Loading contacts…</p> : null}
            {selected && !loadingPartners && partners.length === 0 ? (
              <p className="mt-3 text-sm text-[#5c564c]">This company has no contacts.</p>
            ) : null}
            <ul className="mt-3 divide-y divide-[#efe6d8]">
              {partners.map((partner) => (
                <li key={partner.id} className="flex flex-wrap items-start justify-between gap-3 py-3">
                  <div>
                    <p className="font-medium">{partner.name}</p>
                    <p className="text-sm text-[#5c564c]">
                      {[partner.email, partner.phone, partner.city, partner.country].filter(Boolean).join(" · ") || "No contact details"}
                    </p>
                    {partner.vat ? <p className="text-sm text-[#5c564c]">VAT {partner.vat}</p> : null}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {partner.shared ? (
                      <span className="rounded-full bg-[#f3e2c4] px-2 py-1 text-xs font-medium text-[#8d5a22]">Shared</span>
                    ) : (
                      <span className="rounded-full bg-[#e7f3f2] px-2 py-1 text-xs text-[#0e6b67]">
                        {partner.company_name || "This company"}
                      </span>
                    )}
                    {partner.synthetic ? (
                      <span className="rounded-full bg-[#ece7df] px-2 py-1 text-xs text-[#5c564c]">Synthetic</span>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {syncWarning ? (
        <p className="mt-4 rounded-xl border border-[#e2c48a] bg-[#fff6e4] px-4 py-3 text-sm text-[#8d5a22]">
          Company sync warning: {syncWarning}
        </p>
      ) : null}
      {error ? (
        <p className="mt-4 rounded-xl border border-[#e2b4b4] bg-[#fdf2f2] px-4 py-3 text-sm text-[#8d2f2f]" role="alert">
          {error}
        </p>
      ) : null}
    </main>
  );
}
