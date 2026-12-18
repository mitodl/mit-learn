import { FeatureFlags } from "./feature_flags"
import { useFeatureFlag } from "./useFeatureFlag"
import { EXPLORE, EXPLORE_PAGE } from "./urls"

/**
 * Where "Explore" links go: the Explore page while its flag is on, else the
 * learning materials search.
 */
export const useExploreHref = (): string =>
  useFeatureFlag(FeatureFlags.ExplorePageRedesign) ? EXPLORE_PAGE : EXPLORE
