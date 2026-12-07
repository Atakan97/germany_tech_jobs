import * as React from "react";

export type ButtonVariant =
  | "default"
  | "gold"
  | "secondary"
  | "outline"
  | "ghost"
  | "white"
  | "destructive"
  | "link";

export type ButtonSize = "sm" | "md" | "lg" | "icon";

export interface ButtonProps
  extends Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, "disabled"> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  asChild?: boolean;
  loading?: boolean;
  disabled?: boolean;
  /** Keep the button focusable while disabled. */
  focusableWhenDisabled?: boolean;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
  /** Animate the left icon on hover. */
  leftIconMotion?: "trash" | "mail";
  /** Animate the right icon on hover. */
  rightIconMotion?: "arrow" | "download";
}

function cn(...inputs: Array<string | false | null | undefined>) {
  return inputs.filter(Boolean).join(" ");
}

const leftIconMotionClass = {
  trash: "btn-icon-motion btn-icon-motion--trash",
  mail: "btn-icon-motion btn-icon-motion--mail",
} as const;

const rightIconMotionClass = {
  arrow: "btn-icon-motion btn-icon-motion--arrow",
  download: "btn-icon-motion btn-icon-motion--download",
} as const;

export function buttonVariants({
  variant = "default",
  size = "md",
  className,
}: {
  variant?: ButtonVariant;
  size?: ButtonSize;
  className?: string;
} = {}) {
  return cn(
    "wensity-button",
    `wensity-button--${variant}`,
    `wensity-button--size-${size}`,
    className,
  );
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      className,
      variant = "default",
      size = "md",
      asChild = false,
      loading = false,
      disabled = false,
      focusableWhenDisabled = false,
      leftIcon,
      rightIcon,
      leftIconMotion,
      rightIconMotion,
      children,
      type,
      onClick,
      ...props
    },
    ref,
  ) => {
    const isDisabled = disabled || loading;
    const hasIconMotion = Boolean(leftIconMotion || rightIconMotion);

    const composedClassName = buttonVariants({
      variant,
      size,
      className: cn(hasIconMotion && "group", className),
    });

    const renderContent = (innerChildren: React.ReactNode) => (
      <>
        {loading ? <ButtonSpinner /> : null}
        {!loading && leftIcon ? (
          <span
            className={cn(
              "wensity-button-icon-shell",
              leftIconMotion && leftIconMotionClass[leftIconMotion],
            )}
          >
            {leftIcon}
          </span>
        ) : null}
        {size === "icon" && !loading && !leftIcon && !rightIcon ? (
          <span className="wensity-button-icon-shell wensity-button-icon-shell--center">
            {innerChildren}
          </span>
        ) : (
          <span className="wensity-button-label">{innerChildren}</span>
        )}
        {!loading && rightIcon ? (
          <span
            className={cn(
              "wensity-button-icon-shell",
              rightIconMotion && rightIconMotionClass[rightIconMotion],
            )}
          >
            {rightIcon}
          </span>
        ) : null}
      </>
    );

    if (asChild && React.isValidElement(children)) {
      const child = children as React.ReactElement<{
        className?: string;
        children?: React.ReactNode;
        onClick?: React.MouseEventHandler<HTMLElement>;
      }>;
      const childProps = child.props;

      return React.cloneElement(child, {
        ...props,
        ref,
        "data-wensity-primitive": "",
        "aria-disabled": isDisabled ? true : undefined,
        "aria-busy": loading ? true : undefined,
        "data-disabled": isDisabled ? "" : undefined,
        "data-loading": loading ? "" : undefined,
        className: cn(composedClassName, childProps.className),
        onClick: (event: React.MouseEvent<HTMLElement>) => {
          if (isDisabled) {
            event.preventDefault();
            return;
          }
          childProps.onClick?.(event);
          onClick?.(event as unknown as React.MouseEvent<HTMLButtonElement>);
        },
        children: renderContent(childProps.children),
      } as React.Attributes & Record<string, unknown>);
    }

    return (
      <button
        data-wensity-primitive=""
        ref={ref}
        disabled={focusableWhenDisabled ? undefined : isDisabled}
        aria-disabled={focusableWhenDisabled && isDisabled ? true : undefined}
        aria-busy={loading ? true : undefined}
        data-disabled={isDisabled ? "" : undefined}
        data-loading={loading ? "" : undefined}
        type={type ?? "button"}
        className={composedClassName}
        onClick={(event) => {
          if (isDisabled) {
            event.preventDefault();
            return;
          }
          onClick?.(event);
        }}
        {...props}
      >
        {renderContent(children)}
      </button>
    );
  },
);

Button.displayName = "Button";

function ButtonSpinner() {
  return <span aria-hidden="true" className="wensity-button-spinner" />;
}
