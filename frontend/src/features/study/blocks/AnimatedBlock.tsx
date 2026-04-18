import { motion } from "framer-motion"
import { useBlockInView } from "@/features/study/useBlockInView"
import { getBlockVariants } from "@/features/study/lib/animationVariants"

interface AnimatedBlockProps {
  children: React.ReactNode
  blockType: string
}

export function AnimatedBlock({ children, blockType }: AnimatedBlockProps) {
  const { ref, isInView } = useBlockInView()
  const variants = getBlockVariants(blockType)

  return (
    <motion.div
      ref={ref}
      variants={variants}
      initial="hidden"
      animate={isInView ? "visible" : "hidden"}
      className="transition-[transform,box-shadow] duration-200 hover:-translate-y-0.5 hover:shadow-lg hover:shadow-black/5"
    >
      {children}
    </motion.div>
  )
}
