// /sitemap.xml: the site's pages, the register's years and its incidents.
import { answer, readAll, sitemap } from "./_lib/register.mjs";

export async function onRequest({ request, env, next }) {
  if (!["GET", "HEAD"].includes(request.method)) return next();
  return answer(sitemap(await readAll(env, new URL(request.url).origin)), "application/xml; charset=utf-8");
}
