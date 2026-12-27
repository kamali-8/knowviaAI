"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { askQuestion } from "@/lib/api";
import type { ChatMessage } from "@/lib/types";

interface ChatContextValue {
  messages: ChatMessage[];
  sending: boolean;
  elapsedSeconds: number;
  sendQuestion: (rawQuestion: string) => Promise<void>;
  clearMessages: () => void;
}

const ChatContext = createContext<ChatContextValue | null>(null);

function storageKeyForUser(userId: string): string {
  return `knowvia_chat_history_${userId}`;
}

export function ChatProvider({
  userId,
  children,
}: {
  userId: string;
  children: React.ReactNode;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [hydrated, setHydrated] = useState(false);
  const [sending, setSending] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const sendingRef = useRef(false);
  const activeUserRef = useRef(userId);
  activeUserRef.current = userId;

  // Load this specific user's saved chat history once when user changes
  useEffect(() => {
    setHydrated(false);
    try {
      const saved = localStorage.getItem(storageKeyForUser(userId));
      if (saved) {
        const parsed = JSON.parse(saved) as ChatMessage[];
        setMessages(Array.isArray(parsed) ? parsed : []);
      } else {
        setMessages([]);
      }
    } catch {
      setMessages([]);
    } finally {
      setHydrated(true);
    }
  }, [userId]);

  // Persist only after hydration completes for this user
  useEffect(() => {
    if (!hydrated) return;
    try {
      localStorage.setItem(storageKeyForUser(userId), JSON.stringify(messages));
    } catch {
      // Ignore storage errors
    }
  }, [messages, hydrated, userId]);

  // Elapsed wait counter while Ollama responds
  useEffect(() => {
    if (!sending) {
      setElapsedSeconds(0);
      return;
    }
    const startedAt = Date.now();
    const timer = window.setInterval(() => {
      setElapsedSeconds(Math.floor((Date.now() - startedAt) / 1000));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [sending]);

  const sendQuestion = useCallback(async (rawQuestion: string) => {
    const question = rawQuestion.trim();
    if (!question || sendingRef.current) return;

    const requestUserId = activeUserRef.current;
    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: question,
      timestamp: new Date().toISOString(),
    };

    sendingRef.current = true;
    setSending(true);
    setMessages((prev) => [...prev, userMsg]);

    try {
      const res = await askQuestion(question);
      if (activeUserRef.current !== requestUserId) return;
      const assistantMsg: ChatMessage = {
        id: `a-${Date.now()}`,
        role: "assistant",
        content: res.answer,
        timestamp: new Date().toISOString(),
        sufficient_information: res.sufficient_information,
        citations: res.citations,
        model: res.model,
        retrieved_chunks: res.retrieved_chunks,
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err) {
      if (activeUserRef.current !== requestUserId) return;
      const errorMsg: ChatMessage = {
        id: `e-${Date.now()}`,
        role: "assistant",
        content:
          err instanceof Error
            ? err.message
            : "An unexpected error occurred while generating the answer.",
        timestamp: new Date().toISOString(),
        isError: true,
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }, []);

  const clearMessages = useCallback(() => {
    if (sendingRef.current) return;
    setMessages([]);
    try {
      localStorage.removeItem(storageKeyForUser(activeUserRef.current));
    } catch {
      // Ignore storage errors
    }
  }, []);

  return (
    <ChatContext.Provider
      value={{
        messages,
        sending,
        elapsedSeconds,
        sendQuestion,
        clearMessages,
      }}
    >
      {children}
    </ChatContext.Provider>
  );
}

export function useChat() {
  const ctx = useContext(ChatContext);
  if (!ctx) {
    throw new Error("useChat must be used within a ChatProvider.");
  }
  return ctx;
}
