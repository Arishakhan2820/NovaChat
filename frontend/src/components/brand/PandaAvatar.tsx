const SIZES = {
  xs: "h-8 w-8",
  sm: "h-11 w-11",
  md: "h-14 w-14",
  lg: "h-[4.5rem] w-[4.5rem]",
} as const;

interface PandaAvatarProps {
  size?: keyof typeof SIZES;
  className?: string;
}

/** Compact NovaChat identity mark used beside assistant responses. */
export function PandaAvatar({ size = "sm", className = "" }: PandaAvatarProps) {
  return (
    <span
      className={`inline-grid shrink-0 place-items-center overflow-hidden rounded-full border border-line bg-surface ${SIZES[size]} ${className}`}
    >
      <img
        src="/images/novachat-robot.png"
        alt="NovaChat AI Assistant"
        className="h-full w-full object-contain"
      />
    </span>
  );
}

interface PandaProps {
  className?: string;
  alt?: string;
}

/** Scalable NovaChat identity mark. Decorative unless `alt` is given. */
export function Panda({ className = "", alt = "" }: PandaProps) {
  return (
    <img
      src="/images/novachat-robot.png"
      alt={alt || "NovaChat AI Assistant"}
      className={`object-contain ${className}`}
    />
  );
}
