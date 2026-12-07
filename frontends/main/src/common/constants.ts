export const PostHogEvents = {
  SearchUpdate: "search_update",
  SearchFilterUpdate: "search_filter_update",
  CallToActionClicked: "cta_clicked",
  EnrollCtaClicked: "enroll_cta_clicked",
  CourseCardClicked: "course_card_clicked",
  AskTimClicked: "asktim_clicked",
  SearchAiOverviewDismissed: "search_ai_overview_dismissed",
  LearningResourceDrawerOpen: "lrd_open",
  LearningResourceDrawerView: "lrd_view",
  HeroBrowseTopics: "clicked_hero_browse_topics",
  LRAddToList: "lr_add_to_list",
  ProviderLinkClicked: "provider_link_clicked",
  HomeTopicClicked: "home_topic_clicked",
  HomeSeeAllTopicsClicked: "home_see_all_topics_clicked",
  TopicClicked: "topic_clicked",
  SubTopicClicked: "sub_topic_clicked",
  RelatedTopicClicked: "related_topic_clicked",
  DepartmentLinkClicked: "department_link_clicked",
  ClosedNavDrawer: "closed_nav_drawer",
  OpenedNavDrawer: "opened_nav_drawer",
  ClickedNavBrowseCourses: "clicked_nav_browse_courses",
  ClickedNavBrowsePrograms: "clicked_nav_browse_programs",
  ClickedNavBrowseLearningMaterials: "clicked_nav_browse_learning_materials",
  ClickedNavBrowseTopics: "clicked_nav_browse_topics",
  ClickedNavBrowseDepartments: "clicked_nav_browse_departments",
  ClickedNavBrowseProviders: "clicked_nav_browse_providers",
  ClickedNavBrowseNew: "clicked_nav_browse_new",
  ClickedNavBrowseUpcoming: "clicked_nav_browse_upcoming",
  ClickedNavBrowsePopular: "clicked_nav_browse_popular",
  ClickedNavBrowseFree: "clicked_nav_browse_free",
  ClickedNavBrowseCertificate: "clicked_nav_browse_certificate",
  ClickedNavBrowseFreeCourses: "clicked_nav_browse_free_courses",
  VideoShortsOpened: "video_shorts_opened",
  VideoShortViewed: "video_short_viewed",
  VideoShortsClosed: "video_shorts_closed",
  ClickedNavForOrganizations: "clicked_nav_for_organizations",
  OrgLearningCtaClicked: "org_learning_cta_clicked",
  OrgLearningAudienceSelected: "org_learning_audience_selected",
  OrgLearningFormSubmitted: "org_learning_form_submitted",
  CheckoutCompleted: "checkout_completed",
} as const

export const DigitalCredentialsFAQLink =
  "https://support.learn.mit.edu/hc/en-us/sections/45261233162267-About-Digital-Credentials"

/**
 * The resource_category of vertical (9:16) video shorts, such as MIT Pulse.
 */
export const VIDEO_SHORT_CATEGORY = "Video Short"

/**
 * How many videos a playlist page loads at a time. The video page fetches the
 * same first page, so both decide a shorts playlist from the same videos.
 * A multiple of 4 (the shorts grid's row), and one more than a multiple of 3
 * (a regular playlist's featured video, then rows of 3): on a shorts playlist
 * the first page is the featured four and three full rows.
 */
export const VIDEO_PLAYLIST_PAGE_SIZE = 16
