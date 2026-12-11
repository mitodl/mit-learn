import { fileURLToPath } from "node:url"
import { mergeConfig } from "vite"
import type { StorybookConfig } from "@storybook/nextjs-vite"

const frontendsDir = fileURLToPath(new URL("../..", import.meta.url))
const rootNodeModules = fileURLToPath(
  new URL("../../../node_modules", import.meta.url),
)

const config: StorybookConfig = {
  stories: [
    "../src/**/*.mdx",
    "../src/**/*.stories.tsx",
    "../../ol-components/src/**/*.mdx",
    "../../ol-components/src/**/*.stories.@(tsx|ts)",
    "../../main/src/**/*.stories.tsx",
  ],

  staticDirs: ["./public", "../../main/public"],

  addons: ["@storybook/addon-links", "@storybook/addon-docs"],

  framework: {
    name: "@storybook/nextjs-vite",
    options: {},
  },

  viteFinal: (config) =>
    mergeConfig(config, {
      server: {
        fs: {
          // Vite serves files only from the nearest workspace root, which is
          // frontends/ (it declares its own workspaces), but Yarn installs
          // node_modules at the repo root. Without the root node_modules,
          // Storybook's module mocker runtime 404s on every story in dev.
          // Allowing the whole checkout instead would expose files like
          // env/backend.local.env, which Vite's default deny list misses.
          allow: [frontendsDir, rootNodeModules],
        },
      },
      build: {
        rolldownOptions: {
          onwarn(warning, defaultHandler) {
            // Next and MUI mark hundreds of modules "use client". The
            // directive means nothing in a client-only bundle, and the
            // warnings would bury real ones in the build log.
            if (warning.code === "MODULE_LEVEL_DIRECTIVE") return
            defaultHandler(warning)
          },
        },
      },
    }),

  features: {
    // A dev-only "Get started" progress widget in the sidebar header.
    sidebarOnboardingChecklist: false,
  },

  storySorts: [
    ({ id: a }, { id: b }) => {
      if (a.slice(0, 3) === "old" && b.slice(0, 3) !== "old") {
        return 1
      }
      if (b.slice(0, 3) === "old" && a.slice(0, 3) !== "old") {
        return -1
      }
      return a.localeCompare(b, undefined, { numeric: true })
    },
  ],
}

export default config
