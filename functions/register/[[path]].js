// /register and everything under it (functions/_lib/register.mjs).
import { address, answer, csv, find, incidentPage, missingPage, readAll, redirect, yearPage } from "../_lib/register.mjs";

export async function onRequest({ request, env, next }) {
  if (!["GET", "HEAD"].includes(request.method)) return next();
  const url = new URL(request.url), path = url.pathname;
  if (path !== "/" && path.endsWith("/")) return redirect(path.replace(/\/+$/, ""));
  const byYear = await readAll(env, url.origin);
  // No data at all is a breakdown, never an empty register: search engines must not drop the pages for it.
  if (!byYear.length) return answer("The register cannot be read right now. Please try again in a few minutes.", "text/plain; charset=utf-8", 503, { "Retry-After": "600", "Cache-Control": "no-store" });

  if (path === "/register") return redirect(`/register/${byYear[0][0]}`, 302);
  // An old link to the dashboard (#incident-…), whose article is no longer there: the register still has it.
  const old = /^\/register\/incident-([0-9a-f]{8})$/.exec(path);
  const gone = old && find(byYear.flatMap(([, entries]) => entries), old[1]);
  if (gone) return redirect(address(gone));
  const m = /^\/register\/(\d{4})(\.csv|\/[a-z0-9-]+)?$/.exec(path);
  const year = m && Number(m[1]), list = m && (byYear.find(([y]) => y === year) || [])[1];
  if (list && !m[2]) return answer(yearPage(year, list, byYear.map(([y]) => y)));
  if (list && m[2] === ".csv") return answer(csv(list), "text/csv; charset=utf-8", 200, { "Content-Disposition": `attachment; filename="swiss-cyber-watch-${year}.csv"` });
  const id = m && m[2] && /-([0-9a-f]{8})$/.exec(m[2]);
  if (id) {
    const all = byYear.flatMap(([, entries]) => entries), entry = find(all, id[1]);
    if (entry) return address(entry) === path ? answer(incidentPage(entry, all)) : redirect(address(entry));
  }
  return answer(missingPage(), undefined, 404);
}
