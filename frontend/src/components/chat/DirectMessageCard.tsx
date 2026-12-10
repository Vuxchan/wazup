import type { Conversation } from '@/types/chat'
import ChatCard from './ChatCard'
import { useAuthStore } from '@/stores/useAuthStore'
import { useChatStore } from '@/stores/useChatStore';
import { cn } from '@/lib/utils';
import UserAvatar from './UserAvatar';
import StatusBadge from './StatusBadge';
import UnreadCountBadge from './UnreadCountBadge';
import { useSocketStore } from '@/stores/useSocketStore';

const DirectMessageCard = ({convo}: {convo: Conversation}) => {
    const {user} = useAuthStore();
    const {activeConversationId, setActiveConversation, messages, fetchMessages} = useChatStore();
    const {onlineUsers} = useSocketStore();
    if (!user) return null;

    const otherUser = convo.participants.find((p) => p.id !== user.id);
    if (!otherUser) return null;

    const unreadCount = convo.unreadCounts[user.id];
    const lastMessage = convo.lastMessage?.content ? convo.lastMessage.content : (convo.lastMessage?.sender?.id === user?.id ? "You sent a photo" : "Sent a photo");

    const handleSelectConversation = async (id: string) => {
        setActiveConversation(id);
        if (!messages[id]) {
            await fetchMessages();
        }
    }

    return <ChatCard 
        convoId={convo.id}
        name={otherUser.displayName ?? ""}
        timestamp={convo.lastMessage?.createdAt ? new Date(convo.lastMessage.createdAt) : undefined}
        isActive={activeConversationId === convo.id}
        onSelect={handleSelectConversation}
        unreadCount={unreadCount}
        leftSection={
            <>
                <UserAvatar type='sidebar' name={otherUser.displayName ?? ""} avatarUrl={otherUser.avatarUrl ?? undefined}/>
                <StatusBadge status={onlineUsers.includes(otherUser?.id ?? "") ? "online" : "offline"} />
                {
                    unreadCount > 0 && <UnreadCountBadge unreadCount={unreadCount} />
                }
            </>
        }
        subtitle={
            <p className={cn("text-sm truncate", unreadCount > 0 ? "font-medium text-foreground" : "text-muted-foreground")}>
                {lastMessage}
            </p>
        }
    />
}

export default DirectMessageCard
