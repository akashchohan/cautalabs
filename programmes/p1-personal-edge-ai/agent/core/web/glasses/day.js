// One line for each day, written for Cauta. The same all day, also without a network.
const LINES = [
  "Start small. Start now.", "One clear step beats ten good plans.", "Done today is better than perfect someday.", "Slow is fine. Stopping is not.",
  "Build the thing you wish existed.", "Your pace is still progress.", "Make it work, then make it lovely.", "Energy follows the first five minutes.",
  "Do the hard one while the day is young.", "Curious beats certain.", "What you repeat, you become.", "Rest is part of the work.",
  "Fix one thing. Then the next.", "Small wins count. Count them.", "Be hard to stop and easy to be with.", "Look up. The day is bigger than the screen.",
  "Every expert was once stuck right here.", "Less noise, more craft.", "You have done harder things than this.", "Say it simply. Then do it.",
  "A calm mind is a fast mind.", "Try it. You can always undo it.", "Finish something today, however small.", "Nobody sees the practice. Everybody sees the result.",
  "Keep the promise you made to yourself.", "The best tool is the one you use.", "Ask the question. It saves an hour.", "Leave it better than you found it.",
  "Your future self is watching. Wave.", "Doubt is loud. Work louder.", "Be patient with results, not with effort.", "Today is a good day to begin again.",
  "Walk first. The answer often follows.", "Focus is saying no with a smile.", "Brave is just scared and moving.", "One hour, one thing, no phone.",
  "Bugs are only questions with bad manners.", "Think big, test small.", "You don't need more time. You need a start.", "Good things grow quietly.",
];
export const today = (now = new Date()) => LINES[Math.floor((now - now.getTimezoneOffset() * 60000) / 86400000) % LINES.length];
