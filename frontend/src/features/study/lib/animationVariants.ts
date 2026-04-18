import type { Variants } from "framer-motion"

const defaultVariants: Variants = {
  hidden: { opacity: 0, y: 12 },
  visible: {
    opacity: 1,
    y: 0,
    transition: { duration: 0.45, ease: "easeOut" },
  },
}

const headingVariants: Variants = {
  hidden: { opacity: 0, y: 10 },
  visible: {
    opacity: 1,
    y: 0,
    transition: { duration: 0.4, ease: "easeOut" },
  },
}

const calloutVariants: Variants = {
  hidden: { opacity: 0, x: -8 },
  visible: {
    opacity: 1,
    x: 0,
    transition: { duration: 0.4, ease: "easeOut" },
  },
}

const cardVariants: Variants = {
  hidden: { opacity: 0, scale: 0.97, y: 8 },
  visible: {
    opacity: 1,
    scale: 1,
    y: 0,
    transition: { duration: 0.4, ease: "easeOut" },
  },
}

const staggerContainerVariants: Variants = {
  hidden: { opacity: 0 },
  visible: {
    opacity: 1,
    transition: {
      duration: 0.3,
      ease: "easeOut",
      staggerChildren: 0.06,
    },
  },
}

const staggerItemVariants: Variants = {
  hidden: { opacity: 0, x: -8 },
  visible: {
    opacity: 1,
    x: 0,
    transition: { duration: 0.35, ease: "easeOut" },
  },
}

const scaleUpVariants: Variants = {
  hidden: { opacity: 0, scale: 0.95 },
  visible: {
    opacity: 1,
    scale: 1,
    transition: { duration: 0.45, ease: "easeOut" },
  },
}

const cascadeContainerVariants: Variants = {
  hidden: { opacity: 0 },
  visible: {
    opacity: 1,
    transition: {
      duration: 0.25,
      ease: "easeOut",
      staggerChildren: 0.15,
    },
  },
}

const cascadeItemVariants: Variants = {
  hidden: { opacity: 0, y: 10 },
  visible: {
    opacity: 1,
    y: 0,
    transition: { duration: 0.35, ease: "easeOut" },
  },
}

const timelineStepVariants: Variants = {
  hidden: { opacity: 0, scale: 0 },
  visible: {
    opacity: 1,
    scale: 1,
    transition: { duration: 0.3, ease: [0.34, 1.56, 0.64, 1] },
  },
}

const timelineConnectorVariants: Variants = {
  hidden: { scaleX: 0 },
  visible: {
    scaleX: 1,
    transition: { duration: 0.25, ease: "easeOut" },
  },
}

const timelineConnectorVerticalVariants: Variants = {
  hidden: { scaleY: 0 },
  visible: {
    scaleY: 1,
    transition: { duration: 0.25, ease: "easeOut" },
  },
}

const blockVariantMap: Record<string, Variants> = {
  heading: headingVariants,
  callout: calloutVariants,
  quiz: cardVariants,
  misconception: cardVariants,
  analogy: cardVariants,
  worked_example: cardVariants,
  formula: scaleUpVariants,
  diagram: scaleUpVariants,
  interactive: cardVariants,
}

export function getBlockVariants(blockType: string): Variants {
  return blockVariantMap[blockType] ?? defaultVariants
}

export {
  defaultVariants,
  headingVariants,
  calloutVariants,
  cardVariants,
  staggerContainerVariants,
  staggerItemVariants,
  scaleUpVariants,
  cascadeContainerVariants,
  cascadeItemVariants,
  timelineStepVariants,
  timelineConnectorVariants,
  timelineConnectorVerticalVariants,
}
