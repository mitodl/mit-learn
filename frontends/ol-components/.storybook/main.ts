import { fileURLToPath } from "node:url"
import { mergeConfig } from "vite"
import type { StorybookConfig } from "@storybook/nextjs-vite"

const repoRoot = fileURLToPath(new URL("../../..", import.meta.url))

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
          // node_modules at the repo root. Without this, Storybook's module
          // mocker runtime 404s on every story in dev.
          allow: [repoRoot],
        },
      },
    }),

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
