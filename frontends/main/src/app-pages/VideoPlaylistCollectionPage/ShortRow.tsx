import React from "react"
import Link from "next/link"
import { styled } from "ol-components"
import { formatDurationClockTime } from "ol-utilities"
import type { VideoResource } from "api/v1"
import { ShortImage } from "./ShortsGrid"
import { ShortPlayIcon } from "./shared.styled"

const RowLink = styled(Link, {
  shouldForwardProp: (prop) => prop !== "$current",
})<{ $current?: boolean }>(({ theme, $current }) => ({
  display: "flex",
  alignItems: "center",
  gap: "16px",
  padding: "16px 12px",
  textDecoration: "none",
  "&:hover .short-row-title, &:focus-visible .short-row-title": {
    color: theme.custom.colors.red,
  },
  "&:hover .short-play-icon, &:focus-visible .short-play-icon": {
    opacity: 1,
  },
  // The video being watched: a light gray box.
  ...($current && {
    backgroundColor: theme.custom.colors.lightGray1,
    border: `1px solid ${theme.custom.colors.lightGray2}`,
    borderRadius: "4px",
  }),
}))

/** 64×114: 9:16, rounded. */
const Thumbnail = styled.span(({ theme }) => ({
  position: "relative",
  flexShrink: 0,
  width: "64px",
  height: "114px",
  overflow: "hidden",
  borderRadius: "8px",
  backgroundColor: theme.custom.colors.black,
}))

const Text = styled.span({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "8px",
})

const Title = styled.span(({ theme }) => ({
  ...theme.typography.subtitle3,
  color: theme.custom.colors.darkGray2,
  transition: "color 0.2s",
}))

const Meta = styled.span(({ theme }) => ({
  ...theme.typography.subtitle3,
  color: theme.custom.colors.silverGrayDark,
}))

const NowPlaying = styled.span(({ theme }) => ({
  color: theme.custom.colors.red,
}))

type ShortRowProps = {
  video: VideoResource
  href: string
  /** The video being watched, marked "Now playing". */
  current?: boolean
  className?: string
}

/**
 * A short in a list beside a featured short or a short's player: a small
 * 9:16 thumbnail, the title, and the duration.
 */
const ShortRow: React.FC<ShortRowProps> = ({
  video,
  href,
  current = false,
  className,
}) => {
  const duration = video.video?.duration
    ? formatDurationClockTime(video.video.duration)
    : null
  return (
    <RowLink
      href={href}
      className={className}
      $current={current}
      aria-current={current ? "page" : undefined}
    >
      <Thumbnail aria-hidden>
        {/* Lazy: on phones, the featured panel hides its rows (for cards),
            and a hidden lazy image isn't fetched. On wider screens they're on
            the first screen, so they still load straight away. */}
        <ShortImage video={video} sizes="64px" />
        <ShortPlayIcon className="short-play-icon" />
      </Thumbnail>
      <Text>
        <Title className="short-row-title">{video.title}</Title>
        {(current || duration) && (
          <Meta>
            {current && <NowPlaying>Now playing</NowPlaying>}
            {current && duration && " · "}
            {duration}
          </Meta>
        )}
      </Text>
    </RowLink>
  )
}

export default ShortRow
