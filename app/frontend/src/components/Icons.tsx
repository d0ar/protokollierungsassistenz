/**
 * All icons of the application (requirement 42, ADR-0012): Tabler Icons (MIT), outline
 * style, stroke width 2, in the current text color. Components use only the names
 * exported here, never emoji, symbol characters or own SVGs; the meaning decides the
 * name, so one meaning has one symbol everywhere and can be swapped in one place.
 *
 * Size: 1em next to text (follows the font size); pass a Tailwind size such as
 * "w-4 h-4" for icon-only buttons and big placeholders.
 */

import type { ComponentType } from 'react';
import {
  IconAlertTriangle,
  IconArrowBackUp,
  IconArrowDown,
  IconArrowForwardUp,
  IconArrowLeft,
  IconArrowRight,
  IconArrowUp,
  IconCheck,
  IconChevronDown,
  IconChevronRight,
  IconChevronUp,
  IconCircle,
  IconCircleFilled,
  IconCornerUpLeft,
  IconDeviceDesktop,
  IconDownload,
  IconFileTypeDocx,
  IconFileTypePdf,
  IconFolder,
  IconHourglass,
  IconInfoCircle,
  IconLock,
  IconMicrophone,
  IconPencil,
  IconPlayerPause,
  IconPlayerPlay,
  IconPlayerStop,
  IconPlus,
  IconRefresh,
  IconRewindBackward10,
  IconRewindForward10,
  IconScissors,
  IconSearch,
  IconSettings,
  IconSparkles,
  IconStarFilled,
  IconTrash,
  IconUpload,
  IconUser,
  IconUserCheck,
  IconUsers,
  IconX,
  type IconProps as TablerProps,
} from '@tabler/icons-react';

export interface IconProps {
  className?: string;
}

function icon(Tabler: ComponentType<TablerProps>, label: string) {
  function AppIcon({ className = '' }: IconProps) {
    return (
      <Tabler
        size="1em"
        stroke={2}
        className={`inline-block shrink-0 align-[-0.125em] ${className}`}
        aria-hidden="true"
        focusable="false"
      />
    );
  }
  AppIcon.displayName = label;
  return AppIcon;
}

// ----- actions -----
export const AddIcon = icon(IconPlus, 'AddIcon');
export const EditIcon = icon(IconPencil, 'EditIcon');
export const DeleteIcon = icon(IconTrash, 'DeleteIcon');
export const CloseIcon = icon(IconX, 'CloseIcon');
export const RegenerateIcon = icon(IconRefresh, 'RegenerateIcon');
export const UndoIcon = icon(IconArrowBackUp, 'UndoIcon');
export const RedoIcon = icon(IconArrowForwardUp, 'RedoIcon');
export const BackToPlaceIcon = icon(IconCornerUpLeft, 'BackToPlaceIcon');
export const SplitIcon = icon(IconScissors, 'SplitIcon');
export const SearchIcon = icon(IconSearch, 'SearchIcon');
export const DownloadIcon = icon(IconDownload, 'DownloadIcon');
export const UploadIcon = icon(IconUpload, 'UploadIcon');
export const SettingsIcon = icon(IconSettings, 'SettingsIcon');

// ----- direction and navigation -----
export const BackIcon = icon(IconArrowLeft, 'BackIcon');
export const ForwardIcon = icon(IconArrowRight, 'ForwardIcon');
export const MoveUpIcon = icon(IconArrowUp, 'MoveUpIcon');
export const MoveDownIcon = icon(IconArrowDown, 'MoveDownIcon');
/** open/close a section or menu, previous/next hit */
export const ChevronUpIcon = icon(IconChevronUp, 'ChevronUpIcon');
export const ChevronDownIcon = icon(IconChevronDown, 'ChevronDownIcon');
export const ChevronRightIcon = icon(IconChevronRight, 'ChevronRightIcon');

// ----- status -----
export const CheckIcon = icon(IconCheck, 'CheckIcon');
/** an unmet condition (password rules) */
export const OpenIcon = icon(IconCircle, 'OpenIcon');
export const WarningIcon = icon(IconAlertTriangle, 'WarningIcon');
export const InfoIcon = icon(IconInfoCircle, 'InfoIcon');
export const LockIcon = icon(IconLock, 'LockIcon');
export const WaitIcon = icon(IconHourglass, 'WaitIcon');
/** made automatically (language model) – please check (requirement 38) */
export const SparklesIcon = icon(IconSparkles, 'SparklesIcon');
/** default protocol type (filled: the fill carries the meaning) */
export const StarIcon = icon(IconStarFilled, 'StarIcon');

// ----- people and media -----
export const UserIcon = icon(IconUser, 'UserIcon');
export const SpeakersIcon = icon(IconUsers, 'SpeakersIcon');
/** speaker recognized automatically from a profile */
export const RecognizedIcon = icon(IconUserCheck, 'RecognizedIcon');
export const MicrophoneIcon = icon(IconMicrophone, 'MicrophoneIcon');
export const ScreenIcon = icon(IconDeviceDesktop, 'ScreenIcon');
/** session folder of the recording software (requirement 46) */
export const FolderIcon = icon(IconFolder, 'FolderIcon');
export const PdfIcon = icon(IconFileTypePdf, 'PdfIcon');
export const WordIcon = icon(IconFileTypeDocx, 'WordIcon');
export const PlayIcon = icon(IconPlayerPlay, 'PlayIcon');
export const PauseIcon = icon(IconPlayerPause, 'PauseIcon');
export const StopIcon = icon(IconPlayerStop, 'StopIcon');
/** recording (filled red dot; color comes from the caller) */
export const RecordIcon = icon(IconCircleFilled, 'RecordIcon');
export const SkipBackIcon = icon(IconRewindBackward10, 'SkipBackIcon');
export const SkipForwardIcon = icon(IconRewindForward10, 'SkipForwardIcon');
