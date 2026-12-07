import React from "react"
import Image from "next/image"
import moment from "moment"
import { LinkAdapter, Skeleton, styled } from "ol-components"
import { RiAwardLine, RiPlayFill } from "@remixicon/react"
import {
  CourseResourceCertificationTypeCodeEnum,
  FeaturedListOfferedByEnum,
  ResourceTypeEnum,
  type FeaturedApiFeaturedListRequest as FeaturedListParams,
  type LearningResource,
  type LearningResourcesSearchApiLearningResourcesSearchRetrieveRequest as LearningResourcesSearchRetrieveRequest,
} from "api"
import {
  useFeaturedLearningResourcesList,
  useLearningResourceDetailSetCache,
  useLearningResourcesSearch,
} from "api/hooks/learningResources"
import {
  DEFAULT_RESOURCE_IMG,
  formatDate,
  formatDurationHuman,
  getLearningResourcePrices,
  resourceContentFilesImageSrc,
  useImageWithFallback,
} from "ol-utilities"
import { resourceDrawerPushUrl } from "@/page-components/LearningResourceDrawer/resourceDrawerPushUrl"
import CtaLink from "./CtaLink"
import { EARN_HREF, EXPLORE_HREF, LEARN_HREF } from "./links"

/** Each card features two items. */
const ITEM_COUNT = 2

/**
 * As the current home page's featured carousel: Sloan and Professional
 * Education items show on their own channel pages only.
 */
const FEATURED_OFFERORS = Object.values(FeaturedListOfferedByEnum).filter(
  (offeror) => offeror !== "see" && offeror !== "mitpe",
)

/** Learn: featured free courses. */
export const LEARN_PARAMS: FeaturedListParams = {
  limit: ITEM_COUNT,
  offered_by: FEATURED_OFFERORS,
  resource_type: ["course"],
  free: true,
}

/** Earn: featured paid courses and programs that come with a certificate. */
export const EARN_PARAMS: FeaturedListParams = {
  limit: ITEM_COUNT,
  offered_by: FEATURED_OFFERORS,
  free: false,
  certification: true,
}

/** Explore: the most viewed video, and the most viewed open textbook. */
export const EXPLORE_VIDEO_PARAMS: LearningResourcesSearchRetrieveRequest = {
  resource_type: ["video"],
  sortby: "-views",
  limit: 1,
}
export const EXPLORE_TEXTBOOK_PARAMS: LearningResourcesSearchRetrieveRequest = {
  resource_category: ["Open Textbook"],
  sortby: "-views",
  limit: 1,
}

type Pathway = {
  eyebrow: string
  title: string
  description: string
  linkLabel: string
  href: string
  /** The Earn card: dark gray, white text. */
  dark?: boolean
}

const EXPLORE: Pathway = {
  eyebrow: "Explore",
  title: "Free learning materials",
  description:
    "Ideas from MIT teaching and research, in videos, articles, podcasts, and more.",
  linkLabel: "Explore learning materials",
  href: EXPLORE_HREF,
}

const LEARN: Pathway = {
  eyebrow: "Learn",
  title: "Free MIT courses",
  description:
    "Study subjects in depth with free MIT courses, from approachable introductions to rigorous academic materials.",
  linkLabel: "Browse free courses",
  href: LEARN_HREF,
}

const EARN: Pathway = {
  eyebrow: "Earn",
  title: "Certificates and credentials",
  description:
    "Build practical expertise and earn an MIT certificate or credential through paid courses and programs.",
  linkLabel: "Browse certificates and credentials",
  href: EARN_HREF,
  dark: true,
}

/**
 * The start date of the resource's best run, if it's still to come. Past
 * starts aren't news.
 */
const upcomingStart = (resource: LearningResource) => {
  const run = resource.runs?.find((r) => r.id === resource.best_run_id)
  const start = run?.start_date
  return start && moment(start).isAfter() ? start : null
}

/**
 * The line under the title: a video's length, a document's author, a free
 * course's pace, or a paid one's start, length and format.
 */
const getDetail = (resource: LearningResource): string => {
  if (resource.resource_type === ResourceTypeEnum.Video) {
    return formatDurationHuman(resource.video?.duration ?? "")
  }
  if (resource.resource_type === ResourceTypeEnum.Document) {
    return (
      resource.content_files?.find((file) => file.content_author)
        ?.content_author ??
      resource.offered_by?.name ??
      ""
    )
  }
  if (resource.free) {
    return resource.pace?.[0]?.name ?? ""
  }
  const start = upcomingStart(resource)
  return [
    start && `Starts ${formatDate(start)}`,
    resource.duration,
    resource.delivery?.[0]?.name,
  ]
    .filter(Boolean)
    .join(" · ")
}

/** As on resource cards: a certificate of completion is just "Certificate". */
const certificateName = (resource: LearningResource) =>
  resource.certification_type.code ===
  CourseResourceCertificationTypeCodeEnum.Completion
    ? "Certificate"
    : resource.certification_type.name || "Certificate"

const getPrice = (resource: LearningResource) => {
  if (resource.free) {
    return {
      price: "Free",
      badge: resource.license_cc ? "Open license" : null,
      paid: false,
    }
  }
  return {
    price: getLearningResourcePrices(resource).course.display ?? "Paid",
    badge: resource.certification ? certificateName(resource) : null,
    paid: true,
  }
}

const Cards = styled.div(({ theme }) => ({
  display: "grid",
  gridTemplateColumns: "repeat(3, minmax(0, 1fr))",
  gap: "24px",
  marginTop: "80px",
  [theme.breakpoints.down("md")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
    marginTop: "48px",
  },
}))

/**
 * Colors by card: the Earn card is dark. Set once here, read by the parts
 * below.
 */
const Card = styled.section<{ $dark?: boolean }>(({ theme, $dark }) => {
  const { colors } = theme.custom
  return {
    "--card-bg": $dark ? colors.darkGray2 : colors.white,
    "--card-text": $dark ? colors.white : colors.darkGray2,
    "--card-muted": $dark ? colors.silverGrayLight : colors.silverGrayDark,
    "--card-rule": $dark ? colors.darkGray1 : colors.lightGray2,
    display: "flex",
    flexDirection: "column",
    gap: "24px",
    padding: "32px",
    backgroundColor: "var(--card-bg)",
    border: `1px solid ${colors.lightGray2}`,
    borderRadius: "8px",
    filter: "drop-shadow(0 12px 20px rgba(139, 149, 158, 0.25))",
    [theme.breakpoints.down("sm")]: {
      padding: "24px",
    },
  }
})

const Intro = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "10px",
})

const Eyebrow = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  fontWeight: theme.typography.fontWeightBold,
  textTransform: "uppercase",
  color: "var(--card-muted)",
  margin: 0,
}))

const CardTitle = styled.h2(({ theme }) => ({
  ...theme.typography.h4,
  color: "var(--card-text)",
  margin: 0,
}))

/** Three lines tall, so the cards' "Featured" lists line up. */
const Description = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: "var(--card-muted)",
  minHeight: "54px",
  margin: 0,
  [theme.breakpoints.down("md")]: {
    minHeight: 0,
  },
}))

const Featured = styled.div({
  display: "flex",
  flexDirection: "column",
  flex: "1 0 auto",
})

const FeaturedLabel = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  fontWeight: theme.typography.fontWeightBold,
  color: "var(--card-muted)",
  paddingBottom: "8px",
  borderBottom: "1px solid var(--card-rule)",
  margin: 0,
}))

const Items = styled.ul({
  listStyle: "none",
  margin: 0,
  padding: 0,
})

/** The whole row is clickable, through the title's link. */
const Item = styled.li({
  position: "relative",
  display: "flex",
  gap: "16px",
  alignItems: "flex-start",
  padding: "16px 0",
  borderBottom: "1px solid var(--card-rule)",
})

const Thumbnail = styled.span({
  position: "relative",
  flexShrink: 0,
  width: "60px",
  height: "60px",
  overflow: "hidden",
  borderRadius: "4px",
})

const PlayIcon = styled.span({
  position: "absolute",
  top: "50%",
  left: "50%",
  transform: "translate(-50%, -50%)",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  width: "24px",
  height: "24px",
  borderRadius: "50%",
  backgroundColor: "rgba(255, 255, 255, 0.25)",
  color: "#fff",
  svg: { width: "16px", height: "16px" },
})

const ItemText = styled.div({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "8px",
})

const ItemHeading = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "4px",
})

const ItemType = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  color: "var(--card-muted)",
  margin: 0,
}))

const ItemTitle = styled.h3(({ theme }) => ({
  ...theme.typography.subtitle1,
  lineHeight: 1.5,
  color: "var(--card-text)",
  margin: 0,
  whiteSpace: "nowrap",
  overflow: "hidden",
  textOverflow: "ellipsis",
}))

/** Stretched over the row, so the thumbnail and details click through too. */
const ItemLink = styled(LinkAdapter)({
  color: "inherit",
  textDecoration: "none",
  "&::after": {
    content: '""',
    position: "absolute",
    inset: 0,
  },
  "&:hover": {
    textDecoration: "underline",
  },
})

const ItemDetail = styled.p(({ theme }) => ({
  ...theme.typography.body3,
  color: "var(--card-muted)",
  margin: 0,
}))

const PriceRow = styled.div({
  display: "flex",
  alignItems: "center",
  flexWrap: "wrap",
  gap: "8px",
})

const Price = styled.span(({ theme }) => ({
  ...theme.typography.subtitle2,
  color: "var(--card-text)",
}))

/** White on both card colors. */
const Badge = styled.span<{ $paid?: boolean }>(({ theme, $paid }) => ({
  display: "inline-flex",
  alignItems: "center",
  gap: "4px",
  padding: $paid ? "4px 8px 4px 6px" : "4px 8px",
  ...theme.typography.subtitle3,
  color: $paid
    ? theme.custom.colors.darkGray2
    : theme.custom.colors.silverGrayDark,
  backgroundColor: theme.custom.colors.white,
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "4px",
  whiteSpace: "nowrap",
  svg: { width: "12px", height: "12px", flexShrink: 0 },
}))

/** At the bottom, so the three cards' links line up whatever their items. */
const LinkRow = styled.div({
  marginTop: "auto",
  paddingTop: "24px",
})

const FeaturedItem: React.FC<{ resource: LearningResource }> = ({
  resource,
}) => {
  const image = useImageWithFallback(
    resource.image?.url ?? resourceContentFilesImageSrc(resource),
    DEFAULT_RESOURCE_IMG,
  )
  const onClick = useLearningResourceDetailSetCache(resource)
  const detail = getDetail(resource)
  const { price, badge, paid } = getPrice(resource)
  return (
    <Item>
      <Thumbnail>
        <Image
          src={image.src}
          unoptimized={image.unoptimized}
          onError={image.onError}
          alt=""
          fill
          sizes="60px"
          style={{ objectFit: "cover" }}
        />
        {resource.resource_type === ResourceTypeEnum.Video && (
          <PlayIcon aria-hidden>
            <RiPlayFill />
          </PlayIcon>
        )}
      </Thumbnail>
      <ItemText>
        <ItemHeading>
          <ItemType>{resource.resource_category}</ItemType>
          <ItemTitle title={resource.title}>
            {/* As resource cards: the resource's page for crawlers, its
                drawer on click. */}
            <ItemLink
              href={resource.learn_url}
              pushUrl={() => resourceDrawerPushUrl(resource)}
              onClick={onClick}
            >
              {resource.title}
            </ItemLink>
          </ItemTitle>
          {detail && <ItemDetail>{detail}</ItemDetail>}
        </ItemHeading>
        <PriceRow>
          <Price>{price}</Price>
          {badge && (
            <Badge $paid={paid}>
              {paid && <RiAwardLine aria-hidden />}
              {badge}
            </Badge>
          )}
        </PriceRow>
      </ItemText>
    </Item>
  )
}

const ItemSkeleton: React.FC = () => (
  <Item aria-hidden>
    <Skeleton variant="rectangular" width={60} height={60} />
    <ItemText>
      <Skeleton variant="text" width="30%" />
      <Skeleton variant="text" width="80%" />
      <Skeleton variant="text" width="50%" />
    </ItemText>
  </Item>
)

const PathwayCard: React.FC<{
  pathway: Pathway
  resources: LearningResource[]
  isLoading: boolean
}> = ({ pathway, resources, isLoading }) => {
  const titleId = `pathway-${pathway.eyebrow.toLowerCase()}`
  return (
    <Card $dark={pathway.dark} aria-labelledby={titleId}>
      <Intro>
        <Eyebrow>{pathway.eyebrow}</Eyebrow>
        <CardTitle id={titleId}>{pathway.title}</CardTitle>
        <Description>{pathway.description}</Description>
      </Intro>
      <Featured>
        <FeaturedLabel>Featured</FeaturedLabel>
        <Items aria-busy={isLoading}>
          {isLoading
            ? Array.from({ length: ITEM_COUNT }, (_, i) => (
                <ItemSkeleton key={i} />
              ))
            : resources.map((resource) => (
                <FeaturedItem key={resource.id} resource={resource} />
              ))}
        </Items>
        <LinkRow>
          <CtaLink href={pathway.href} light={pathway.dark}>
            {pathway.linkLabel}
          </CtaLink>
        </LinkRow>
      </Featured>
    </Card>
  )
}

/** Explore, Learn and Earn: three ways in, each with two featured items. */
const PathwayCards: React.FC = () => {
  const video = useLearningResourcesSearch(EXPLORE_VIDEO_PARAMS)
  const textbook = useLearningResourcesSearch(EXPLORE_TEXTBOOK_PARAMS)
  const learn = useFeaturedLearningResourcesList(LEARN_PARAMS)
  const earn = useFeaturedLearningResourcesList(EARN_PARAMS)
  const explore = [
    ...(video.data?.results ?? []),
    ...(textbook.data?.results ?? []),
  ]
  return (
    <Cards>
      <PathwayCard
        pathway={EXPLORE}
        resources={explore}
        isLoading={video.isLoading || textbook.isLoading}
      />
      <PathwayCard
        pathway={LEARN}
        resources={(learn.data?.results ?? []).slice(0, ITEM_COUNT)}
        isLoading={learn.isLoading}
      />
      <PathwayCard
        pathway={EARN}
        resources={(earn.data?.results ?? []).slice(0, ITEM_COUNT)}
        isLoading={earn.isLoading}
      />
    </Cards>
  )
}

export default PathwayCards
