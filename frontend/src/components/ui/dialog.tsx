import { Dialog } from "@base-ui/react/dialog"

import { cn } from "@/lib/utils"

const DialogRoot = Dialog.Root
const DialogTrigger = Dialog.Trigger
const DialogClose = Dialog.Close
const DialogTitle = Dialog.Title
const DialogDescription = Dialog.Description

function DialogBackdrop({ className, ...props }: Dialog.Backdrop.Props) {
  return (
    <Dialog.Backdrop
      className={cn(
        "fixed inset-0 z-[99] bg-black/50 transition-opacity data-[ending-style]:opacity-0 data-[starting-style]:opacity-0",
        className,
      )}
      {...props}
    />
  )
}

function DialogPopup({ className, ...props }: Dialog.Popup.Props) {
  return (
    <Dialog.Portal>
      <DialogBackdrop />
      <Dialog.Popup
        className={cn(
          "fixed top-1/2 left-1/2 z-[100] w-80 -translate-x-1/2 -translate-y-1/2 rounded-xl border border-border bg-card p-5 shadow-lg transition-all data-[ending-style]:scale-95 data-[ending-style]:opacity-0 data-[starting-style]:scale-95 data-[starting-style]:opacity-0",
          className,
        )}
        {...props}
      />
    </Dialog.Portal>
  )
}

export {
  DialogRoot,
  DialogTrigger,
  DialogClose,
  DialogTitle,
  DialogDescription,
  DialogBackdrop,
  DialogPopup,
}
