"""Web evidence: client and handler candidates, Nuxt request tracing, policy constants and deployment routes."""

from pathlib import Path
from types import SimpleNamespace
import unittest

from support import PROBE, collect_web_links, run_cli

from deployment_routes import compose_services, deployment_context, gateway_blocks, proxy_candidates
from java_evidence import hints
from web_links import facts


class SourceEvidenceTests(unittest.TestCase):
    """Separating executable registrations from comments, strings and documentation."""

    def http(self, filename, source):
        return [(line, key) for line, role, key in facts(Path(filename), source.splitlines())
                if role in {"request", "handler"} and key is not None]

    def test_http_candidates_work_for_react_and_node_without_java(self):
        self.assertEqual(self.http("App.jsx", 'function App() { const request = fetch("/api/items"); }'),
                         [(1, "GET /api/items")])
        self.assertEqual(self.http("server.js", 'app.get("/api/items", handler);'),
                         [(1, "GET /api/items")])

    def test_literal_spring_routes_ignore_comments_and_strings(self):
        source = """package sample;
        // @RequestMapping("/stale")
        @RequestMapping(value = "/items", produces = "application/json")
        class ItemController {
          // @GetMapping("/deleted")
          private String example = "@PostMapping(\\"/fake\\")";
          private String doc = """
        # The Java multiline text block below is deliberately fake source.
        source += '"""\nclass Example { @GetMapping("/documented") }\n""";\n'
        source += """
          @GetMapping
          Object list() { return null; }
          @GetMapping(produces = "application/json")
          Object alternate() { return null; }
          @GetMapping(path = {"/{id}", "/by/{id}"}, params = {"q=a,b"})
          Object one() { return null; }
          @PostMapping(path = Routes.COMPUTED)
          Object dynamic() { return null; }
        }
        """
        keys = [key for _, key in self.http("ItemController.java", source)]
        self.assertEqual(keys, ["GET /items", "GET /items", "GET /items/{}", "GET /items/by/{}"])

    def test_nested_records_do_not_hide_or_supply_outer_routes(self):
        source = """@RequestMapping("/items")
        class Items {
            @GetMapping Object list() { return null; }
            record Item(long id) {}
            static class Module {
                @GetMapping("/internal") Object internal() { return null; }
            }
        }
        """
        self.assertEqual(self.http("Items.java", source), [(3, "GET /items")])

    def test_unresolved_class_path_does_not_default_to_root(self):
        source = '@RequestMapping(path = Prefix.API)\nclass Items {\n@GetMapping("/items")\n}'
        self.assertEqual(self.http("Items.java", source), [])

    def test_only_live_client_calls_are_candidates(self):
        source = """
        <!-- <script>fetch("/stale")</script> -->
        <template><p>fetch("/documentation")</p></template>
        <script setup>
        // fetch("/disabled");
        const example = 'fetch("/example")';
        fetch("/items");
        </script>
        """
        self.assertEqual(self.http("items.vue", source), [(7, "GET /items")])

    def test_jsp_comments_do_not_register_forms(self):
        source = '<%-- <form action="/old"></form> --%>\n<form method="post" action="/items"></form>'
        self.assertEqual(self.http("items.jsp", source), [(2, "POST /items")])

    def test_nuxt_relative_url_is_only_a_hint(self):
        source = """<script setup>
        // $fetch<Item>('stale')
        const value = $fetch<Item | { data: Item }>('rankings', { baseURL: apiBase })
        </script>"""
        self.assertEqual(list(hints(Path("rankings.vue"), source.splitlines())), [(3, "nuxt_request", "rankings")])
        self.assertEqual(self.http("rankings.vue", source), [])

    def test_static_web_trace_sees_browser_storage_only_in_executable_code(self):
        source = [
            '<script src="filters.js"></script>',
            '<script>',
            '// localStorage.setItem("old", "demo");',
            'const example = "sessionStorage.clear()";',
            'window.localStorage.setItem("filters", value);',
            '</script>',
        ]
        self.assertEqual(list(hints(Path("index.html"), source)),
                         [(1, "view", "script src=filters.js"),
                          (5, "browser_storage", "window.localStorage.setItem(")])

    def test_sql_hints_ignore_comments_and_example_strings(self):
        source = "-- UPDATE retired SET flag = 1;\nSELECT 'UPDATE fake SET flag = 1';\nUPDATE items SET flag = 1;"
        self.assertEqual(list(hints(Path("items.sql"), source.splitlines())), [(3, "sql", "UPDATE items")])


def analyze_nuxt(screen, extra=None, limit=100):
    return collect_web_links({"ui/pages/list.vue": screen, **(extra or {})}, limit=limit, max_files=30)


class NuxtRequestTests(unittest.TestCase):
    def test_inline_options_pair_by_method_and_include_base_evidence(self):
        screen = """<script setup>
$fetch<Row[]>('orders', {
    query: { method: 'DELETE', tags: ['a', 'b'] },
    baseURL: '/api/', method: 'post'
})
</script>"""
        server = """@RequestMapping("/api") class Orders {
@PostMapping("/orders") Object save() { return null; }
@GetMapping("/orders") Object list() { return null; }
}"""
        result = analyze_nuxt(screen, {"Orders.java": server})
        links = {item["key"]: item for item in result["candidates"]}
        self.assertEqual(links["GET /api/orders"]["status"], "unpaired")
        post = links["POST /api/orders"]
        self.assertEqual(post["status"], "one_candidate")
        req, = post["evidence"]["request"]
        self.assertEqual((req["line"], req["base_option_line"]), (2, 4))
        self.assertEqual(post["evidence"]["handler"], [{"path": "Orders.java", "line": 2}])

    def test_top_level_const_with_shorthand_and_explicit_option(self):
        result = analyze_nuxt("""<script setup>
const baseURL = '/api'
$fetch('orders', { baseURL })
$fetch('/api/orders', { baseURL: baseURL })
</script>""")
        row, = result["candidates"]
        self.assertEqual(row["key"], "GET /api/orders")
        self.assertEqual([r["base_declaration_line"] for r in row["evidence"]["request"]], [2, 2])

    def test_runtime_base_keeps_source_locations_and_only_related_selected_config(self):
        result = analyze_nuxt("""<script setup>
const apiBase = import.meta.server ? config.apiBase : config.public.apiBase
$fetch('orders', { baseURL: apiBase })
</script>""", {"ui/nuxt.config.ts": "export default defineNuxtConfig({\n runtimeConfig: {} })",
               "sibling/nuxt.config.ts": "export default defineNuxtConfig({runtimeConfig:{}})"})
        self.assertEqual(result["candidates"], [])
        item, = result["unresolved_requests"]
        self.assertEqual((item["reason"], item["base_declaration_line"]), ("unresolved_base_url", 2))
        self.assertEqual(item["config_hints"], [{"path": "ui/nuxt.config.ts", "line": 2}])

    def test_dynamic_or_external_input_never_joins(self):
        for call, reason in (
            ("$fetch('orders')", "relative_url_without_base"),
            ("$fetch(url)", "dynamic_url"),
            ("$fetch('/api/orders', opts)", "dynamic_options"),
            ("$fetch('/api/orders', { ...opts })", "dynamic_options"),
            ("$fetch('/api/orders', { onRequest: rewrite })", "dynamic_options"),
            ("$fetch('/api/orders', { method })", "dynamic_or_unsupported_method"),
            ("$fetch('orders', { baseURL: 'https://external.test/api' })", "unresolved_base_url"),
            ("$fetch('//external.test/api/orders')", "external_or_unsupported_url"),
            ("$fetch('orders', { baseURL: '/' })", "relative_url_without_base"),
        ):
            with self.subTest(call=call):
                result = analyze_nuxt("<script>" + call + "</script>")
                self.assertEqual(result["candidates"], [])
                self.assertEqual(result["unresolved_requests"][0]["reason"], reason)

    def test_shadowing_cross_script_and_continued_expressions_do_not_fold(self):
        for source in (
            "const api = '/wrong'; function use({baseURL: api}) { $fetch('orders', { baseURL: api }) }",
            "{ const api = '/wrong'; } $fetch('orders', { baseURL: api })",
            "const api = '/wrong'</script><script> $fetch('orders', { baseURL: api })",
            "const api = '/wrong'\n + suffix\n $fetch('orders', { baseURL: api })",
        ):
            with self.subTest(source=source):
                result = analyze_nuxt("<script>" + source + "</script>")
                self.assertEqual(result["candidates"], [])
                self.assertEqual(result["unresolved_requests"][0]["reason"], "unresolved_base_url")

    def test_markup_comments_strings_and_other_clients_are_excluded(self):
        result = analyze_nuxt("""<template>$fetch('/wrong')</template>
<script>
// $fetch('/old')
const example = "$fetch('/fake')"
custom.$fetch('/other')
$fetch('/api/orders')
</script>""")
        self.assertEqual([r["key"] for r in result["candidates"]], ["GET /api/orders"])
        self.assertEqual(result["unresolved_requests"], [])

    def test_unresolved_obeys_evidence_limit(self):
        result = analyze_nuxt("<script>$fetch(dynamic); $fetch('/valid')</script>", limit=1)
        self.assertEqual(len(result["unresolved_requests"]), 1)
        self.assertEqual(result["coverage"]["stopped_at"], "evidence limit")
        self.assertEqual(result["candidates"], [])

    def test_custom_fetch_binding_needs_its_own_implementation(self):
        for binding in ("import { client as $fetch } from './api'", "function $fetch(url) {}"):
            result = analyze_nuxt("<script>" + binding + "\n$fetch('/api/orders')</script>")
            self.assertEqual(result["candidates"], [])
            unresolved, = result["unresolved_requests"]
            self.assertEqual(unresolved["reason"], "unverified_fetch_binding")


class JavaConstantTests(unittest.TestCase):
    def links(self, files, enabled=True):
        result = collect_web_links(files, max_files=10, java_constants=enabled)
        return {row["key"]: row for row in result["candidates"] if row["family"] == "java_constant"}

    def test_use_and_declaration_require_the_same_owner(self):
        files = {"Page.java": """package ui;
import rules.Limits;
class Page {
    int days = Limits.DAYS;
    String sample = "Limits.DAYS";
    // int old = Limits.DAYS;
}""", "Limits.java": """package rules;
class Limits {
    public static final int DAYS = 3;
    class Other { static final int DAYS = 5; }
}""", "other/Limits.java": "package other; class Limits { static final int DAYS = 1; }"}
        self.assertFalse(self.links(files, enabled=False))
        result = self.links(files)
        self.assertEqual(result["other.Limits.DAYS"]["status"], "unpaired")
        row = result["rules.Limits.DAYS"]
        self.assertEqual(row["status"], "one_candidate")
        self.assertEqual(row["evidence"], {"constant_use": [{"path": "Page.java", "line": 4}],
                                          "constant_declaration": [{"path": "Limits.java", "line": 3}]})
        files["profile/Limits.java"] = files["Limits.java"]
        self.assertEqual(self.links(files)["rules.Limits.DAYS"]["status"], "ambiguous")


NUXT_CONFIG = """export default defineNuxtConfig({runtimeConfig:{
    apiBase: process.env.BUILD_ORIGIN, public: { apiBase: '/api' }
}})"""
PAGE = """<script setup>
const cfg = useRuntimeConfig()
const base = import.meta.server ? cfg.apiBase : cfg.public.apiBase
// $fetch('fake',{baseURL:base})
$fetch('items',{baseURL:base})
</script>"""
API_PLUGIN = """export default defineNuxtPlugin(() => {
const cfg = useRuntimeConfig()
const base = import.meta.server ? cfg.apiBase : cfg.public.apiBase
function send(method, url) { return $fetch(url, {method, baseURL:base}) }
const api = {get: (url) => send('GET', url)}
return { provide: { api } }
})"""


def analyze_routes(files, trace=True):
    return collect_web_links(files, trace_routes=trace)


class RouteTraceTests(unittest.TestCase):
    def test_sides_and_method_and_duplicate_handlers(self):
        files = {"web/List.vue": PAGE, "web/nuxt.config.ts": NUXT_CONFIG,
                 "other/nuxt.config.ts": NUXT_CONFIG.replace("/api", "/wrong"),
                 "a.js": "app.get('/api/items', read); app.post('/api/items', write)",
                 "b.js": "router.get('/api/items', list)"}
        old = analyze_routes(files, False)
        result = analyze_routes(files)
        traces = result.pop("route_traces")
        self.assertEqual(result, old)
        ssr, browser = traces
        self.assertEqual((ssr["side"], ssr["status"], ssr["boundary"]), ("ssr", "unresolved", "runtime_default_expression"))
        step = ssr["steps"][0]
        self.assertEqual((step["runtime_env"], step["expression_env_names"]), ("NUXT_API_BASE", ["BUILD_ORIGIN"]))
        self.assertEqual((browser["side"], browser["candidate_path"], browser["status"]), ("browser", "/api/items", "ambiguous"))
        self.assertEqual({h["path"] for h in browser["handlers"]}, {"a.js", "b.js"})

    def test_status_filter_keeps_only_requested_pairings_and_counts_the_rest(self):
        files = {"a.js": "app.get('/api/items', read)", "b.js": "axios.get('/api/items')",
                 "c.js": "app.get('/api/lonely', read)"}
        everything = collect_web_links(files)
        self.assertEqual({row["status"] for row in everything["candidates"]}, {"one_candidate", "unpaired"})
        paired = collect_web_links(files, status=["one_candidate"])
        self.assertEqual([row["key"] for row in paired["candidates"]], ["GET /api/items"])
        self.assertEqual(paired["coverage"]["candidates_filtered_out"], len(everything["candidates"]) - 1)

    def test_a_search_that_stopped_early_says_unpaired_is_not_missing(self):
        files = {"A.java": "package a;\nclass A {\n  private B b;\n  void x() { b.one(); b.two(); }\n}",
                 "b.js": "app.get('/api/items', read)", "c.js": "axios.get('/api/items')"}
        self.assertNotIn("incomplete", collect_web_links(files))
        cut = collect_web_links(files, limit=3)
        self.assertIn("evidence limit", cut["incomplete"])
        self.assertFalse([row for row in cut["candidates"] if row["family"] == "http"])
        only = collect_web_links(files, limit=3, family=["http"])
        self.assertNotIn("incomplete", only)
        self.assertEqual([(row["key"], row["status"]) for row in only["candidates"]],
                         [("GET /api/items", "one_candidate")])
        code, report, _ = run_cli(PROBE, "--root", ".", "web-links", "a.js", "--trace-routes", "--family", "mybatis")
        self.assertEqual((code, report["error"]), (1, "--trace-routes needs --family http."))

    def test_trace_without_handler_says_when_the_search_was_cut_short(self):
        files = {"web/List.vue": PAGE, "web/nuxt.config.ts": NUXT_CONFIG,
                 "a.js": "app.get('/api/items', read)"}
        complete = collect_web_links(files, trace_routes=True)
        self.assertNotIn("stopped_at", complete["coverage"])
        self.assertEqual([t["status"] for t in complete["route_traces"] if t["side"] == "browser"], ["conditional"])
        cut = collect_web_links(files, limit=2, trace_routes=True)
        self.assertEqual(cut["coverage"]["stopped_at"], "evidence limit")
        unmapped = [t for t in cut["route_traces"] if t["boundary"] == "handler_mapping"]
        self.assertTrue(unmapped)
        self.assertTrue(all(t["search_stopped_at"] == "evidence limit" for t in unmapped))
        self.assertFalse(any("search_stopped_at" in t for t in complete["route_traces"]))

    def test_import_and_injection_and_transport_must_join(self):
        files = {"app/nuxt.config.ts": NUXT_CONFIG, "app/plugins/api.ts": API_PLUGIN,
                 "app/service.js": "export const Items = {list(client) {return client.get('items')}}",
                 "app/caller.js": "import { Items } from './service'\nconst { $api } = useNuxtApp()\nItems.list($api)",
                 "api.js": "app.get('/api/items', read)"}

        def caller():
            return [t for t in analyze_routes(files)["route_traces"] if t["request"]["path"].endswith("caller.js")]

        ssr, browser = caller()
        self.assertEqual(browser["status"], "conditional")
        self.assertEqual({s["path"] for s in browser["steps"]}, {"app/caller.js", "app/service.js", "app/plugins/api.ts"})
        files["app/plugins/api.ts"] = API_PLUGIN.replace("$fetch(url,", "$fetch(other,")
        only, = caller()
        self.assertEqual(only["boundary"], "injected_client_provider")
        files["app/caller.js"] = files["app/caller.js"].replace("./service", "./missing")
        only, = caller()
        self.assertEqual((only["boundary"], only["status"], only["handlers"]), ("service_call", "unresolved", []))
        self.assertEqual(only["request"]["service_call"], "Items.list")

    def service_traces(self, service, caller, name="app/services/items.ts"):
        files = {"app/nuxt.config.ts": NUXT_CONFIG, "app/plugins/api.ts": API_PLUGIN, name: service,
                 "app/caller.ts": caller, "api.js": "app.get('/api/items', read); app.get('/api/other', read)"}
        traces = [t for t in analyze_routes(files)["route_traces"] if t["request"]["path"] == "app/caller.ts"]
        return sorted({(t["candidate_path"] or t["boundary"]) for t in traces if t["side"] != "ssr"})

    def test_services_are_traced_in_the_shapes_projects_write_them(self):
        use = "const { $api } = useNuxtApp()\nItems.list($api)\n"
        named = "import { Items } from './services/items'\n" + use
        default = "import Items from './services/items'\n" + use
        method = "list(client) { return client.get('items') }"
        shapes = {
            "one of several imports": ("export const Items = {" + method + "}",
                                       "import { Other, Items } from './services/items'\n" + use),
            "a renamed import": ("export const things = {" + method + "}",
                                 "import { things as Items } from './services/items'\n" + use),
            "an instance of a class": ("class Service {\n  other(x) { if (x) { return 1 } }\n  " + method
                                       + "\n}\nexport const Items = new Service()", named),
            "a default-exported instance": ("class Service { " + method + " }\nexport default new Service()", default),
            "a default-exported name": ("const svc = {" + method + "}\nexport default svc\n", default),
            "a default-exported object": ("export default {" + method + "}", default),
            "static methods": ("export class Items { static async " + method + " }", named),
            "an export list": ("const svc = {" + method + "}\nexport { svc as Items }", named),
            "an arrow member": ("export const Items = { list: async (client) => client.get('items') }", named),
            "a shorthand member": ("function list(client) { return client.get('items') }\n"
                                   "export const Items = { list }", named),
            "typed code": ("export class Service {\n  async list(client: Client, page?: number): Promise<Item[]> {\n"
                           "    return client.get<Page<Item>>('items')\n  }\n}\n"
                           "export const Items: Service = new Service()", named),
        }
        for shape, (service, caller) in shapes.items():
            with self.subTest(shape):
                self.assertEqual(self.service_traces(service, caller), ["/api/items"])
        self.assertEqual(self.service_traces(shapes["static methods"][0], named, "app/services/items/index.ts"),
                         ["/api/items"])

    def test_a_template_variable_that_fills_a_path_segment_matches_a_path_parameter(self):
        files = {"app/nuxt.config.ts": NUXT_CONFIG, "app/plugins/api.ts": API_PLUGIN,
                 "app/a.ts": "const { $api } = useNuxtApp()\n$api.get(`items/${item.id}/notes?page=${page ? 1 : 2}`)",
                 "api.js": "app.get('/api/items/:id/notes', read); app.get('/api/items/:id', other)"}
        browser, = [t for t in analyze_routes(files)["route_traces"]
                    if t["request"]["path"] == "app/a.ts" and t["side"] == "browser"]
        self.assertEqual((browser["candidate_path"], browser["status"], len(browser["handlers"])),
                         ("/api/items/{}/notes", "conditional", 1))

    def test_plain_functions_that_receive_the_client_are_traced(self):
        caller = "import { load } from './services/items'\nconst { $api } = useNuxtApp()\nload($api)\n"
        for service in ("export async function load(client) { return client.get('items') }",
                        "export const load = (client) => client.get('items')\n\nfetchOther(client.get('other'))",
                        "export const load = client => client.get('items')"):
            with self.subTest(service):
                self.assertEqual(self.service_traces(service, caller), ["/api/items"])

    def test_a_call_that_cannot_be_traced_is_listed_instead_of_dropped(self):
        use = "const { $api } = useNuxtApp()\n"
        caller = "import { Items } from './services/items'\n" + use + "Items.list($api)\n"
        for service in ("export const Items = {...rest, list(client) { return client.get('items') }}",
                        "export const Items = makeService()",
                        "class A { list(c) { return c.get('items') }\n list(c) { return c.get('other') } }\n"
                        "export const Items = new A()",
                        "export const Items = { list({ client }) { return client.get('items') } }",
                        "export const Items = { list(client) { return client.get(`items/${id}${query}`) } }",
                        "export const Items = { list(client) { return client.get(`${base}/items`) } }",
                        "export const Items = { list(client) { client = other; return client.get('items') } }",
                        "const Items = { list(client) { return client.get('items') } }"):
            with self.subTest(service):
                self.assertEqual(self.service_traces(service, caller), ["service_call"])
        self.assertEqual(self.service_traces("", use + "store.load($api)\n$api.get(path)\n"), ["service_call"])
        self.assertEqual(self.service_traces("", use + "if ($api) console.log($api)\n"), [])

    def test_absolute_base_preserves_host_and_joins_the_complete_request_path(self):
        screen = PAGE.replace("'items'", "'/api/items'")
        config = NUXT_CONFIG.replace("process.env.BUILD_ORIGIN", "'https://catalog.test:8080/api'")
        files = {"web/List.vue": screen, "web/nuxt.config.ts": config,
                 "a.js": "app.get('/api/api/items', read); app.get('/api/items', other)"}
        ssr, browser = analyze_routes(files)["route_traces"]
        self.assertEqual(ssr["steps"][0]["default_origin"], "https://catalog.test:8080")
        self.assertEqual((ssr["candidate_path"], browser["candidate_path"]), ("/api/api/items", "/api/items"))
        files["web/nuxt.config.ts"] = config.replace("https:", "")
        ssr, _ = analyze_routes(files)["route_traces"]
        self.assertEqual(ssr["boundary"], "runtime_default_expression")
        self.assertFalse(ssr["handlers"])

    def test_missing_selected_config_does_not_take_parent_app(self):
        files = {"nuxt.config.ts": NUXT_CONFIG, "other/nuxt.config.ts": "export default defineNuxtConfig({})",
                 "other/List.vue": PAGE}
        ssr, browser = analyze_routes(files)["route_traces"]
        for trace in (ssr, browser):
            self.assertEqual(trace["app"], "other")
            self.assertEqual(trace["boundary"], "config_declaration")

    def test_scope_and_overridden_plugin_do_not_supply_a_route(self):
        files = {"app/nuxt.config.ts": NUXT_CONFIG, "app/plugins/api.ts": API_PLUGIN,
                 "app/List.vue": "<script setup>\n{const { $api } = useNuxtApp()}\n$api.get('items')\n</script>"}
        self.assertFalse(any(t["request"]["path"].endswith(".vue") for t in analyze_routes(files)["route_traces"]))
        files["app/List.vue"] = files["app/List.vue"].replace("{const", "const").replace("App()}", "App()")
        files["app/plugins/second.ts"] = "export default defineNuxtPlugin(() => ({provide:{api: other}}))"
        only, = [t for t in analyze_routes(files)["route_traces"] if t["request"]["path"].endswith(".vue")]
        self.assertEqual(only["boundary"], "injected_client_provider")
        self.assertFalse(only["handlers"])

    def test_nested_provider_and_redirected_transport_remain_unresolved(self):
        files = {"app/nuxt.config.ts": NUXT_CONFIG,
                 "app/List.vue": "<script setup>\nconst { $api } = useNuxtApp()\n$api.get('items')\n</script>"}
        for body in (
            API_PLUGIN.replace("return { provide: { api } }", "function unused() { return { provide: { api } } }"),
            API_PLUGIN.replace("return $fetch", "url += '/elsewhere'; return $fetch"),
        ):
            with self.subTest(body=body):
                files["app/plugins/api.ts"] = body
                only, = [t for t in analyze_routes(files)["route_traces"] if t["request"]["path"].endswith(".vue")]
                self.assertEqual(only["boundary"], "injected_client_provider")


class DeploymentRouteTests(unittest.TestCase):
    def test_proxy_preserve_replace_and_exact_with_scoped_services(self):
        compose = "services:\n  api:\n    environment:\n      BUILD_ORIGIN: x\nnetworks:\n  ghost:".splitlines()
        services, env = compose_services(Path("stack.yml"), compose, {"BUILD_ORIGIN"})
        self.assertEqual(list(services), ["api"])
        self.assertEqual(env["BUILD_ORIGIN"][0]["line"], 4)
        blocks = gateway_blocks(Path("gw.conf"), """upstream pool { server api:8080; }
server { server_name internal; location /api/ { proxy_pass http://pool; } }
server { server_name public; location / { proxy_pass http://wrong; }
location /api/ { proxy_pass http://pool/v2/; }
location = /api/root { proxy_pass http://pool/v3; } }""".splitlines())
        candidates = list(proxy_candidates(blocks, services, "/api/rows"))
        self.assertEqual([c["path"] for c in candidates], ["/api/rows", "/v2/rows"])
        self.assertEqual(candidates[0]["members"][0]["compose_service"]["line"], 2)
        self.assertEqual([c["path"] for c in proxy_candidates(blocks, services, "/api/root")], ["/api/root", "/v3"])

    def test_absolute_default_and_unverified_regex_and_mount(self):
        blocks = gateway_blocks(Path("gw.conf"), """http {
include other.conf;
server { listen 443 ssl; server_name a.test; location /api/ { proxy_pass "http://api:8080/"; }
location ~ private { return 403; } }
server { listen 443 ssl; server_name b.test; location /api/ { proxy_pass http://archive; } }
}""".splitlines())
        mount = {"service": "gateway", "matches_selection": True}
        match, = list(proxy_candidates(blocks, {}, "/api/rows", origin="https://a.test", mounts=[mount]))
        self.assertEqual(match["path"], "/rows")
        self.assertEqual(match["listen"], ["443 ssl"])
        self.assertEqual(match["conditions_to_verify"], ["include", "regex_location_precedence"])
        self.assertFalse(list(proxy_candidates(blocks, {}, "/api/rows", origin="https://offsite.test")))

    def test_deployment_uses_selected_mount_and_build_context(self):
        files = {"web/List.vue": PAGE, "web/nuxt.config.ts": NUXT_CONFIG,
                 "api/server.js": "app.get('/items', list)",
                 "archive/server.js": "app.get('/items', archived)",
                 "deploy.yml": """services:
  api:
    build:
      context: ./api
  web:
    environment:
      BUILD_ORIGIN: "${GATEWAY_ORIGIN}"
  gateway:
    volumes:
      - ./gw.conf:/etc/nginx/conf.d/default.conf:ro""",
                 "gw.conf": "server {location /api/ {proxy_pass http://api/;}}"}
        args = SimpleNamespace(compose="deploy.yml", gateway="gw.conf", environment="local", exclude=[], max_files=20)

        def analyze_with_deployment():
            result = analyze_routes(files)
            result["coverage"]["files_read"] = []
            deployment_context(None, args, result, lambda _, path, __: files[path.as_posix()].splitlines())
            return result

        result = analyze_with_deployment()
        self.assertTrue(result["deployment"]["gateway_mounts"][0]["matches_selection"])
        ssr, browser = result["route_traces"]
        supply, = ssr["steps"][0]["compose_env_declarations"]["BUILD_ORIGIN"]
        self.assertEqual(supply["value_kind"], "interpolated")
        proxy, = browser["proxy_candidates"]
        self.assertEqual({h["path"] for h in proxy["handler_candidates"]}, {"api/server.js", "archive/server.js"})
        target, = proxy["members"]
        self.assertEqual(target["build_context_handler_candidates"], [{"path": "api/server.js", "line": 1}])
        self.assertEqual((browser["status"], browser["boundary"]), ("conditional", "deployment_binding"))
        files["deploy.yml"] = files["deploy.yml"].replace("./gw.conf", "./other.conf")
        self.assertEqual(analyze_with_deployment()["route_traces"][1]["boundary"], "selected_gateway_mount")


if __name__ == "__main__":
    unittest.main()
