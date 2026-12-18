import React from "react"
import { renderWithProviders, screen, within } from "@/test-utils"
import { factories } from "api/test-utils"
import { formatDuration } from "ol-utilities"
import EpisodeList from "./EpisodeList"

const makeEpisodes = (count: number) =>
  Array.from({ length: count }, () =>
    factories.learningResources.podcastEpisode(),
  )

describe("EpisodeList", () => {
  test.each(["box", "rules"] as const)(
    "renders a row per episode, each linking to the episode (%s)",
    (variant) => {
      const episodes = makeEpisodes(3)
      renderWithProviders(
        <EpisodeList episodes={episodes} count={3} variant={variant} />,
      )
      const items = screen.getAllByRole("listitem")
      expect(items).toHaveLength(3)
      episodes.forEach((episode, i) => {
        expect(within(items[i]).getByText("Podcast")).toBeInTheDocument()
        expect(
          within(items[i]).getByRole("link", { name: episode.title }),
        ).toHaveAttribute("href", episode.learn_url)
      })
    },
  )

  test("describes each link with the episode's duration", () => {
    const episode = factories.learningResources.podcastEpisode()
    episode.podcast_episode.duration = "PT1H13M44S"
    renderWithProviders(
      <EpisodeList episodes={[episode]} count={1} variant="box" />,
    )
    expect(
      screen.getByRole("link", { name: episode.title }),
    ).toHaveAccessibleDescription(formatDuration("PT1H13M44S"))
  })

  test("leaves out the duration when an episode has none", () => {
    const episode = factories.learningResources.podcastEpisode()
    episode.podcast_episode.duration = null
    renderWithProviders(
      <EpisodeList episodes={[episode]} count={1} variant="box" />,
    )
    const link = screen.getByRole("link", { name: episode.title })
    expect(link).not.toHaveAttribute("aria-describedby")
  })

  test("shows `count` placeholder rows while loading", () => {
    renderWithProviders(
      <EpisodeList
        episodes={makeEpisodes(2)}
        isLoading
        count={5}
        variant="rules"
      />,
    )
    const items = screen.getAllByRole("listitem")
    expect(items).toHaveLength(5)
    expect(screen.queryByRole("link")).not.toBeInTheDocument()
  })
})
