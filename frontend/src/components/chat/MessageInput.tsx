import { useAuthStore } from "@/stores/useAuthStore"
import { Button } from "../ui/button";
import { ImagePlus, Send } from "lucide-react";
import { Input } from "../ui/input";
import React, { useRef, useState } from "react";
import EmojiPicker from "./EmojiPicker";
import type { Conversation } from "@/types/chat";
import { useChatStore } from "@/stores/useChatStore";
import { toast } from "sonner";

const MessageInput = ({selectedConvo}: {selectedConvo: Conversation}) => {
    const {user} = useAuthStore();
    const {sendDirectMessage, sendGroupMessage, createConversation, fakeConversation, sendImage} = useChatStore();
    const [value, setValue] = useState("");
    const fileInputRef = useRef<HTMLInputElement>(null);

    if (!user) return;

    const sendMessage = async () => {
        if (!value.trim()) return;
        const currValue = value;
        setValue("");

        try {
            if (selectedConvo.type === "direct") {
                const participants = selectedConvo.participants;
                const otherUser = participants.filter((p) => p.id !== user.id)[0];
                if (fakeConversation) await createConversation("direct", "", [otherUser.id]);
                await sendDirectMessage(otherUser.id, currValue);
            } else {
                await sendGroupMessage(selectedConvo.id, currValue);
            }
        } catch (error) {
            console.error(error);
            toast.error("Error while sending message. Please try again!")
        }
    };

    const handleKeyPress = (e: React.KeyboardEvent) => {
        if (e.key === "Enter") {
            e.preventDefault();
            sendMessage();
        }
    }

    const handleClick = () => {
        fileInputRef.current?.click();
    };

    const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
        const file = e.target.files?.[0];
        if (!file) return;

        const formData = new FormData();

        formData.append("file", file);

        await sendImage(formData);
    }

    return (
        <div className="flex items-center gap-2 p-3 min-h-[56px] bg-background">
            <Button variant="ghost" size="icon" className="hover:bg-primary/10 transition-smooth" onClick={handleClick}>
                <ImagePlus className="size-4"/>
            </Button>

            <Input type="file" hidden ref={fileInputRef} onChange={handleUpload}/>

            <div className="flex-1 relative">
                <Input onKeyPress={handleKeyPress} value={value} onChange={(e) => setValue(e.target.value)}
                    placeholder="Texting..." className="pr-20 h-9 bg-white border-border/50 focus:border-primary/50 transition-smooth resize-none"
                ></Input>
                <div className="absolute right-2 top-1/2 transform -translate-y-1/2 flex items-center gap-1">
                    <Button asChild variant="ghost" size="icon"
                    className="size-8 hover:bg-primary/10 transition-smooth">
                        <div>
                            <EmojiPicker onChange={(emoji: string) => setValue(`${value}${emoji}`)}/>
                        </div>
                    </Button>
                </div>
            </div>
            <Button className="bg-gradient-chat hover:shadow-glow transition-smooth hover:scale-105" disabled={!value.trim()} 
                onClick={sendMessage}
            >
                <Send className="size-4 text-white"/>
            </Button>
        </div>
    )
}

export default MessageInput
